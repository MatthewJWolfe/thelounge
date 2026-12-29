"""On-demand network latency. Only the local reader can supply destinations."""
import asyncio
from collections import deque
from dataclasses import dataclass
from ipaddress import ip_address, ip_network
import json
import math
import re
import socket
from statistics import median
import struct
import subprocess
import time


INTERVAL = 10
FRESH = 8
SESSION = re.compile('[0-9a-f]{32}')
UNICAST6 = ip_network('2000::/3')
SPECIAL6 = [ip_network(prefix) for prefix in ('2001::/23', '2002::/16', '3fff::/20')]


def public_address(value):
    if not isinstance(value, str) or '%' in value:
        return None
    try:
        ip = ip_address(value)
    except ValueError:
        return None
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local:
        return None
    if ip.version == 6 and (ip not in UNICAST6 or any(ip in block for block in SPECIAL6)):
        return None
    if ip.version == 4 and (str(ip).startswith(('192.0.0.', '192.88.99.')) or str(ip) == '168.63.129.16'):
        return None
    return str(ip)


def probe(address):
    """One numeric iputils echo. Never expose diagnostic output or a destination."""
    ip = public_address(address)
    if not ip:
        return None
    try:
        command = ['/usr/bin/ping', '-6' if ':' in ip else '-4', '-n', '-q',
                   '-c', '1', '-W', '1', '-w', '1', ip]
        result = subprocess.run(command, timeout=2, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                env={'LC_ALL': 'C'})
        if result.returncode == 0:
            match = re.search(rb'min/avg/max/\w+ = [\d.]+/([\d.]+)/', result.stdout)
            if match:
                ms = float(match[1])
                if math.isfinite(ms) and 0 <= ms <= 1000:
                    return ms
    except (OSError, subprocess.TimeoutExpired, ValueError):
        pass
    return None


@dataclass
class Reading:
    started: float
    task: asyncio.Task
    sessions: set
    samples: deque


class Meter:
    """All state is local to one event loop. Roster updates never schedule probes."""
    def __init__(self, clock=time.monotonic, sample=probe):
        self.clock = clock
        self.sample = sample
        self.targets = {}
        self.readings = {}
        self.expires = 0

    def update(self, roster):
        now = self.clock()
        self.targets = {s: ip for s, v in roster.items()
                        if SESSION.fullmatch(s) and (ip := public_address(v))}
        self.expires = now + FRESH
        for ip, reading in list(self.readings.items()):
            reading.sessions = {s for s in reading.sessions if self.targets.get(s) == ip}
            if not reading.sessions:
                reading.samples.clear()
                # Keep the rate limit across a reconnect, but retire the result.
                if now - reading.started >= INTERVAL:
                    del self.readings[ip]

    async def _sample(self, ip, samples):
        try:
            value = await asyncio.to_thread(self.sample, ip)
        except OSError:
            return None
        if value is None:
            return None
        now = self.clock()
        samples.append((now, value))
        return round(median(v for t, v in samples if now - t <= 60), 1)

    async def measure(self, session):
        now = self.clock()
        ip = self.targets.get(session)
        if not ip or now >= self.expires:
            return None
        reading = self.readings.get(ip)
        if not reading or (reading.task.done() and now - reading.started >= INTERVAL):
            # Shed excess load instead of queueing echoes after windows have closed.
            if sum(not r.task.done() for r in self.readings.values()) >= 8:
                return None
            samples = reading.samples if reading and reading.sessions else deque(maxlen=5)
            sessions = {s for s, addr in self.targets.items() if addr == ip}
            task = asyncio.create_task(self._sample(ip, samples))
            reading = self.readings[ip] = Reading(now, task, sessions, samples)
        if session not in reading.sessions:
            return None
        result = await asyncio.shield(reading.task)
        if self.clock() < self.expires and session in reading.sessions and self.targets.get(session) == ip:
            return result
        return None


class Worker:
    def __init__(self):
        self.meter = Meter()
        self.source = None

    async def handle(self, reader, writer):
        peer = writer.get_extra_info('socket')
        _, uid, _ = struct.unpack('3i', peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        try:
            if uid == 0:
                # Only the root-owned TeamSpeak reader sends private mapping frames.
                self.source = writer
                while self.source is writer:
                    # The reader waits up to 15 seconds when the server is empty.
                    # A live target still expires after FRESH without an update.
                    line = await asyncio.wait_for(reader.readline(), 24)
                    if not line or self.source is not writer:
                        break
                    self.meter.update(json.loads(line))
            else:
                token = (await asyncio.wait_for(reader.readexactly(32), 1)).decode('ascii')
                if SESSION.fullmatch(token):
                    ms = await self.meter.measure(token)
                    writer.write(json.dumps(ms).encode() + b'\n')
                    await writer.drain()
        except (OSError, ValueError, asyncio.IncompleteReadError):
            pass
        finally:
            if writer is self.source:
                self.source = None
                self.meter.update({})
            writer.close()


async def main():
    # A single systemd-owned local stream socket, no public listener.
    server = await asyncio.start_unix_server(Worker().handle, sock=socket.socket(fileno=3), limit=16384)
    async with server:
        await server.serve_forever()


if __name__ == '__main__':
    asyncio.run(main())
