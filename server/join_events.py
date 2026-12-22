"""Separate TeamSpeak join notifications from replies on a local query channel."""
from query_pace import paced
import socket
import time


class JoinChannel:
    def __init__(self, channel):
        self.channel=channel
        self.pending=False
        self.tail=b''
        self.last_command=time.monotonic()

    def sendall(self, data):
        self.channel.settimeout(12)
        paced(self.channel.sendall,data)
        self.last_command=time.monotonic()

    def read(self):
        data=self.channel.recv(65536)
        if not data:
            raise EOFError('TeamSpeak query disconnected')
        lines=(self.tail+data).split(b'\n')
        self.tail=lines.pop()
        if len(self.tail)>4194304:
            raise ValueError('Incomplete query message')
        replies=[]
        for line in lines:
            line=line.strip(b'\r')
            if line.startswith(b'notifycliententerview '):
                for row in line.split(b'|'):
                    if b'client_type=0' in row.split():
                        self.pending=True
            elif line and not line.startswith(b'notify'):
                replies.append(line+b'\n')
        return b''.join(replies)

    def recv(self, size):
        # The existing adapter reads whole lines until its error/status line.
        # Keep joins that arrive during a command for the next scan.
        deadline=time.monotonic()+12
        while True:
            remaining=deadline-time.monotonic()
            if remaining<=0:
                raise TimeoutError('TeamSpeak command timed out')
            self.channel.settimeout(remaining)
            reply=self.read()
            if reply:
                return reply

    def wait(self, run):
        while not self.pending:
            remaining=240-(time.monotonic()-self.last_command)
            if remaining<=0:
                run('whoami')
                continue
            self.channel.settimeout(remaining)
            try:
                self.read()
            except socket.timeout:
                run('whoami')
        self.pending=False


def watch(query, scan):
    paced(query.connect)
    try:
        channel=JoinChannel(query.ch)
        query.ch=channel
        query.run('servernotifyregister event=server')
        # Everyone who joined before registration completed is covered here.
        channel.pending=False
        scan()
        print('Listening for voice joins after initial scan',flush=True)
        while True:
            channel.wait(query.run)
            scan()
    finally:
        query.ssh.close()


if __name__=='__main__':
    # Only the permission service loads its existing, host-private role policy.
    import match
    seen=set()
    watch(match.q,lambda: match.scan(seen))
