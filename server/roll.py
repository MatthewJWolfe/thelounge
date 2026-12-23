"""TeamSpeak chat commands. Validate and queue notifications before issuing any queries."""
from collections import deque
from dataclasses import dataclass
import ctypes
from pathlib import Path
import re
import secrets
import time

MAXIMUM = (1 << 63) - 1
USAGE = f'Use !roll or !roll 100. Enter a whole number from 1 to {MAXIMUM}.'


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
        if 1 <= maximum <= MAXIMUM:
            return maximum
    return -1


def escape(s):
    return s.replace('\\', '\\\\').replace('|', '\\p').replace('/', '\\/').replace(' ', '\\s').replace('\n', '\\n')


def unescape(s):
    return re.sub(r'\\(.)', lambda m: {'s':' ', 'n':'\n', 'p':'|', '/':'/', '\\':'\\'}.get(m[1], ' '), s)


def display_name(raw):
    name = unescape(raw)
    return ''.join(c for c in name if c.isprintable() and c not in '[]').strip()[:48] or 'Player'


def clean(text):
    return ' '.join(''.join(c if c.isprintable() else ' ' for c in text if c not in '[]').split())


def outgoing(mode, target, message, *, multiline=False):
    # Stay below the text limit even with multi-byte nicknames.
    # Only bot-formatted replies may span lines. Escape each LF on the query wire.
    text = '\n'.join(map(clean, message.split('\n'))) if multiline else clean(message)
    if len(text.encode()) > 960:
        text = text.encode()[:950].decode('utf8', 'ignore') + '…'
    return mode, target, f'sendtextmessage targetmode={int(mode)} target={int(target)} msg={escape(text)}'


@dataclass(frozen=True)
class Request:
    mode: int
    target: int
    sender: int
    uid: str
    name: str
    command: str
    args: str

    def reply(self, message):
        return outgoing(self.mode, self.target, message)

    def private(self, message, *, multiline=False):
        return outgoing(1, self.sender, message, multiline=multiline)


class Commands:
    def __init__(self, draw, clock=time.monotonic, handler=None):
        self.handler = handler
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
            message = unescape(fields.get('msg', '')).strip()
            parts = message.split(None, 1)
            if not parts or not parts[0].startswith('!'):
                continue
            command = parts[0][1:].lower()
            if command != 'roll' and (not self.handler or command not in self.handler.commands):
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
            request = Request(int(mode), target, int(sender), unescape(fields.get('invokeruid', '')),
                              name, command, parts[1] if len(parts) == 2 else '')
            self.queue.append((now, request))

    def next_reply(self):
        while self.queue:
            when, request = self.queue.popleft()
            if self.clock()-when > 12:
                continue
            if request.command != 'roll':
                return self.handler.handle(request)
            maximum = parse('!roll ' + request.args)
            if maximum < 1:
                message = USAGE
            else:
                try:
                    # Keep the shared sampler zero-based for shuffles and player selection.
                    n = roll(maximum - 1, self.draw) + 1
                    message = f'{request.name} rolled {n} (1-{maximum})'
                except OSError:
                    message = 'Roll unavailable. Please try again.'
            return request.reply(message)
        return None
