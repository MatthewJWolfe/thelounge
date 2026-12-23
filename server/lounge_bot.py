"""Event-driven TeamSpeak bot. One server listener, one chat subscription per occupied room."""
import select
import socket
import sys
import time

from bot_commands import Lounge
from channel_time import apply_event, snapshot
from live import Feed
from query_pace import paced
from roll import Commands, Seed, escape, unescape


def bot_name(channel, suffix=''):
    label = ''.join(c if c.isprintable() else ' ' for c in channel).strip() or 'Channel'
    # Keep both ends of long names to distinguish similarly named channels.
    space = 30 - len(suffix) - len(' bot')
    if len(label) > space:
        end = min(10, (space - 1) * 2 // 5)
        label = label[:space-1-end].rstrip() + '…' + label[-end:].lstrip()
    return label + suffix + ' bot'



class Session:
    def __init__(self, room=None):
        # The host adapter has module-level connection handles. Save each pair
        # immediately and never use its global run() for an established session.
        import roles
        paced(roles.connect)
        self.ssh = roles.ssh
        self.feed = Feed(roles.ch)
        try:
            who = self.run('whoami')[0]
            self.id = int(who['client_id'])
            self.room = int(who['client_channel_id'])
            if room is not None and room != self.room:
                self.run(f'clientmove clid={self.id} cid={room}')
                self.room = int(self.run('whoami')[0]['client_channel_id'])
                if self.room != room:
                    raise RuntimeError('Unexpected channel')
        except Exception:
            self.close()
            raise

    def run(self, command):
        result = self.feed.run(command)
        self.last = time.monotonic()
        return result

    def close(self):
        self.ssh.close()

    def rename(self, channel):
        if getattr(self, 'named_for', None) == channel:
            return
        # Query nicknames share a namespace with users and other channels.
        for name in (bot_name(channel), bot_name(channel, f' #{self.room}'), f'Channel {self.room} bot'):
            try:
                self.run('clientupdate client_nickname='+escape(name))
            except RuntimeError:
                continue
            self.named_for = channel
            return
        print('Nickname unavailable for room', self.room, flush=True)

    def listen(self, bot, primary):
        if primary:
            self.run('servernotifyregister event=server')
            self.run('servernotifyregister event=channel id=0')
            self.run('servernotifyregister event=textserver')
        self.feed.on_notify = lambda line: bot.notify(self, line, primary)
        if primary:
            bot.refresh_names()
        else:
            self.rename(bot.names.get(self.room, f'Channel {self.room}'))
        self.run(f'servernotifyregister event=textchannel id={self.room}')
        self.run('servernotifyregister event=textprivate')


class Bot:
    def __init__(self, draw):
        self.lounge = Lounge(self, draw)
        self.commands = Commands(draw, handler=self.lounge)
        self.rooms = {}
        self.active = {}
        self.refresh = 0
        self.retry = {}
        self.keep_until = {}
        self.primary = None
        self.names = {}
        self.names_dirty = False

    def online(self, *, groups=False):
        rows = self.primary.run('clientlist -uid -times -away' + (' -groups' if groups else ''))
        return [c for c in rows if c.get('client_type') == '0']

    def is_server_admin(self, client):
        # Only the current voice client's normal server groups can grant the override.
        # Use the server's group definition, never the nickname or a channel role.
        memberships = client.get('client_servergroups', '').split(',')
        if not all(g.isdecimal() for g in memberships):
            return False
        admins = [g.get('sgid') for g in self.primary.run('servergrouplist')
                  if g.get('type') == '1' and g.get('name') == r'Server\sAdmin']
        return len(admins) == 1 and admins[0] in memberships

    def refresh_names(self):
        # Run outside notification callbacks to avoid interleaved Query replies.
        self.names_dirty = False
        self.names = {int(r['cid']): unescape(r['channel_name'])
                      for r in self.primary.run('channellist')}
        for room, session in list(self.rooms.items()):
            if room in self.names:
                session.rename('lounge' if session is self.primary else self.names[room])

    def notify(self, session, line, primary):
        if line.startswith(b'notifytextmessage '):
            self.commands.notify(line, session.room, server=primary, private=True, own_id=session.id)
        elif primary:
            if line.startswith((b'notifychannelcreated ', b'notifychanneledited ', b'notifychanneldeleted ')):
                self.names_dirty = True
                return
            if line.startswith(b'notifyclientmoved '):
                for row in line.split(b'|'):
                    fields = dict(part.split(b'=', 1) for part in row.split() if b'=' in part)
                    for listener in list(self.rooms.values()):
                        if fields.get(b'clid') != str(listener.id).encode():
                            continue
                        # Never reply from a listener moved to an unrelated chat.
                        if fields.get(b'ctid') == str(listener.room).encode():
                            continue
                        if listener is self.primary:
                            raise ConnectionError('Bot moved')
                        self.remove(listener.room)
            try:
                self.active = apply_event(self.active, line)
                if line.startswith(b'notifycliententerview '):
                    self.lounge.jobs.joined(line)
                if line.startswith(b'notifyclientleftview '):
                    self.prune()
            except (KeyError, ValueError, TypeError):
                self.refresh = 0

    def prune(self):
        for sid in list(self.lounge.away):
            if str(sid) not in self.active:
                del self.lounge.away[sid]
        for key in list(self.lounge.countdowns):
            if key[0] == 1 and str(key[1]) not in self.active:
                del self.lounge.countdowns[key]

    def remove(self, room):
        self.rooms.pop(room).close()
        self.keep_until.pop(room, None)

    def reconcile(self, now):
        wanted = {int(item[1]) for item in self.active.values()}
        wanted.add(self.primary.room)
        for room in list(self.rooms):
            if room in wanted:
                self.keep_until[room] = now + 10
            elif self.keep_until.get(room, 0) <= now:
                self.remove(room)
        for room in sorted(wanted - self.rooms.keys()):
            if now < self.retry.get(room, 0):
                continue
            if len(self.rooms) >= 26:
                break
            # One setup per pass so existing chats get a turn between joins.
            self.retry[room] = now + 60
            session = None
            try:
                session = Session(room)
                session.listen(self, False)
                self.rooms[room] = session
                self.retry.pop(room, None)
                print('Channel listener ready', room, flush=True)
            except Exception as exc:
                if session:
                    session.close()
                print('Channel listener deferred', room, type(exc).__name__, flush=True)
            break

    def dispatch(self):
        reply = self.commands.next_reply()
        if reply:
            self.send(reply)

    def send(self, reply):
        mode, target, command = reply
        session = self.primary if mode in (1, 3) else self.rooms.get(target)
        if session:
            try:
                session.run(command)
                return True
            except RuntimeError:
                # No retries for a message. The previous attempt may have arrived.
                print('Chat response refused', flush=True)
        return False

    def serve(self):
        self.primary = Session()
        self.rooms[self.primary.room] = self.primary
        try:
            self.primary.listen(self, True)
            print('Server and default channel listener ready', flush=True)
            while True:
                now = time.monotonic()
                if now >= self.refresh:
                    self.active = snapshot(self.primary.run('clientlist'))
                    self.prune()
                    self.refresh = now + 90
                if self.names_dirty:
                    self.refresh_names()
                self.reconcile(now)
                channels = {s.feed.ch:s for s in self.rooms.values()}
                timeout = .1 if self.lounge.countdowns else 1
                ready, _, _ = select.select(list(channels), [], [], 0 if self.commands.queue else timeout)
                for ch in ready:
                    session = channels[ch]
                    if self.rooms.get(session.room) is not session:
                        continue
                    try:
                        list(session.feed.read(1))
                    except socket.timeout:
                        continue
                    except (OSError, EOFError):
                        if session is self.primary:
                            raise
                        self.remove(session.room)
                        self.retry[session.room] = now + 30
                self.lounge.tick()
                self.dispatch()
                for session in list(self.rooms.values()):
                    if now-session.last >= 180:
                        who = session.run('whoami')[0]
                        if int(who['client_channel_id']) != session.room:
                            raise RuntimeError('Unexpected channel change')
                        break
        finally:
            for session in self.rooms.values():
                session.close()


def self_test(draw):
    # Isolated private round trip between two owned Query sessions.
    import re
    bot = Session()
    try:
        client = Session()
        try:
            commands = Commands(draw)
            bot.feed.on_notify = lambda line: commands.notify(line, None, private=True)
            received = []
            def receive(line):
                fields = dict(x.split('=',1) for x in line.decode().split()[1:] if '=' in x)
                if fields.get('invokerid') == str(bot.id):
                    received.append(unescape(fields.get('msg','')))
            client.feed.on_notify = receive
            for session in (bot, client):
                session.run('servernotifyregister event=textprivate')
            client.run(f'sendtextmessage targetmode=1 target={bot.id} msg='+escape('!roll 100'))
            list(bot.feed.read(5))
            mode, target, command = commands.next_reply()
            if mode != 1 or target != client.id:
                raise RuntimeError('Unexpected self-test target')
            bot.run(command)
            list(client.feed.read(5))
            m = re.search(r' rolled ([0-9]+) \(0-100\)$',received[0])
            if len(received) != 1 or not m or not 0 <= int(m[1]) <= 100:
                raise RuntimeError('Unexpected self-test result')
            print('Private round trip OK, sample roll:', int(m[1]))
        finally:
            client.close()
    finally:
        bot.close()


if __name__ == '__main__':
    seed = Seed()
    seed()
    if sys.argv[1:] == ['--self-test']:
        self_test(seed)
    else:
        try:
            Bot(seed).serve()
        except Exception as exc:
            print('Bot disconnected', type(exc).__name__, flush=True)
            sys.exit(1)
