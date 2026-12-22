"""TeamSpeak chat commands. Only fixed replies and numeric destinations reach the wire."""
from collections import deque
import ctypes
from pathlib import Path
import re
import secrets
import time

MAXIMUM = (1 << 63) - 1
USAGE = 'Use !roll or !roll 100. Enter a whole number from 0 to 9223372036854775807.'


class Seed:
    def __init__(self):
        self.read = ctypes.CDLL(str(Path(__file__).with_name('roll_seed.so'))).lounge_seed
        self.read.argtypes = [ctypes.POINTER(ctypes.c_ulonglong)]
        self.read.restype = ctypes.c_int

    def __call__(self):
        value = ctypes.c_ulonglong()
        if not self.read(ctypes.byref(value)):
            raise OSError('No hardware entropy')
        # Keep an independent OS source as well as a fresh CPU sample per draw.
        return value.value ^ secrets.randbits(64)


def roll(maximum, draw):
    if not 0 <= maximum <= MAXIMUM:
        raise ValueError('Out of range')
    mask = (1 << maximum.bit_length()) - 1
    for _ in range(128):
        value = draw() & mask
        if value <= maximum:
            return value
    raise OSError('Random source unavailable')


def parse(message):
    fields = message.strip().split()
    if not fields or fields[0].lower() != '!roll':
        return None
    if len(fields) == 1:
        return 100
    if len(fields) == 2 and re.fullmatch('[0-9]{1,19}', fields[1]):
        maximum = int(fields[1])
        if maximum <= MAXIMUM:
            return maximum
    return -1


def escape(s):
    return s.replace('\\', '\\\\').replace('|', '\\p').replace('/', '\\/').replace(' ', '\\s')


def unescape(s):
    return re.sub(r'\\(.)', lambda m: {'s':' ', 'p':'|', '/':'/', '\\':'\\'}.get(m[1], ' '), s)


def display_name(raw):
    name = unescape(raw)
    return ''.join(c for c in name if c.isprintable() and c not in '[]').strip()[:48] or 'Player'


class Commands:
    def __init__(self, draw, clock=time.monotonic):
        self.draw, self.clock = draw, clock
        self.recent = deque()
        self.queue = deque()

    def notify(self, line, room, server=False, private=False, own_id=None):
        # The server supplies the routing metadata. Never use command arguments as targets.
        if not line.startswith(b'notifytextmessage '):
            return
        for row in line.partition(b' ')[2].decode('utf-8','replace').split('|'):
            fields = dict(part.split('=', 1) for part in row.split() if '=' in part)
            mode = fields.get('targetmode')
            sender = fields.get('invokerid', '')
            if sender == str(own_id) or not re.fullmatch('[0-9]{1,10}', sender):
                continue
            if mode == '2' and room:
                target = int(room)
            elif mode == '3' and server:
                target = 1
            elif mode == '1' and private:
                target = int(sender)
            else:
                continue
            maximum = parse(unescape(fields.get('msg', '')))
            if maximum is None:
                continue
            now = self.clock()
            while self.recent and now-self.recent[0][0] >= 6:
                self.recent.popleft()
            if len(self.recent) >= 8 or len(self.queue) >= 8:
                continue
            if any(uid == sender and now-t < 2 for t,uid in self.recent):
                continue
            self.recent.append((now, sender))
            name = display_name(fields.get('invokername', ''))
            self.queue.append((now, int(mode), target, name, maximum))

    def next_reply(self):
        while self.queue:
            when, mode, target, name, maximum = self.queue.popleft()
            if self.clock()-when > 12:
                continue
            if maximum < 0:
                message = USAGE
            else:
                try:
                    n = roll(maximum, self.draw)
                    message = f'{name} rolled {n} (0-{maximum})'
                except OSError:
                    message = 'Roll unavailable. Please try again.'
            return mode, target, f'sendtextmessage targetmode={mode} target={target} msg={escape(message)}'
        return None
