"""Durable timers and identity-addressed private messages. Single writer."""
from pathlib import Path
import json
import os
import re

from bot_stats import Usage, duration, lookup, records, stamp
from roll import clean, outgoing, unescape

DAY = 86400
QUEUE = Path('/var/lib/lounge-bot/pending.json')


def seconds(text):
    match = re.fullmatch(r'([0-9]{1,7})([smhd]?)', text.lower())
    if match:
        value = int(match[1]) * {'':1, 's':1, 'm':60, 'h':3600, 'd':DAY}[match[2]]
        if 1 <= value <= 30 * DAY:
            return value
    raise Usage('Use a duration from 1s to 30d, e.g. 30s, 5m, 2h or 1d.')


def split_tell(text):
    match = re.fullmatch(r'(?:"([^"]+)"|(\S+))\s+(.+)', text)
    if not match or not clean(match[3]):
        raise Usage('Use !tell nickname message or !tell "Two Words" message. DM the bot for privacy.')
    return match[1] or match[2], clean(match[3])


class Jobs:
    def __init__(self, path=QUEUE):
        self.path = path
        self.items = json.loads(path.read_text()) if path.exists() else []
        self.retry = 0

    def save(self, items):
        tmp = self.path.with_suffix('.tmp')
        with tmp.open('w', encoding='utf8') as stream:
            os.fchmod(stream.fileno(), 0o600)
            json.dump(items, stream)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(self.path)
        self.items = items

    def add(self, req, online, now):
        kind = req.command
        uid = req.uid
        owner = [j for j in self.items if j['owner'] == uid and j['kind'] == kind]
        if req.args.lower() == 'cancel':
            if owner:
                self.save([j for j in self.items if j not in owner])
            return req.private(f'Cancelled {len(owner)} pending {kind} request(s).')
        if len(owner) >= 5 or len(self.items) >= 200:
            raise Usage(f'Queue full. Use !{kind} cancel to clear your pending requests.')
        item = dict(owner=uid, uid=uid, kind=kind, due=now, mode=1, target=0)
        if kind == 'tell':
            nick, text = split_tell(req.args)
            person = lookup(records(online, now), nick)
            target = person.get('uid')
            if not target:
                raise Usage('That person needs to join the current server first.')
            if target == uid:
                raise Usage('Use !remind for yourself.')
            if sum(j['kind']=='tell' and j['uid']==target for j in self.items) >= 10:
                raise Usage('Their inbox is full.')
            item.update(uid=target, text=f'Message from {req.name} ({stamp(now)}) — {text}')
            ack = f'Queued for private delivery to {clean(nick)} when online.'
        else:
            span, _, label = req.args.partition(' ')
            delay = seconds(span)
            text = clean(label)
            if kind == 'remind' and not text:
                raise Usage('Use !remind 10m check the oven')
            item['due'] += delay
            if kind == 'timer':
                item.update(mode=req.mode, target=req.target,
                            text=f"Time’s up! {req.name} • {duration(delay)}" + (f' — {text}' if text else ''))
                ack = f'{req.name} started a {duration(delay)} timer.'
            else:
                item['text'] = f'Reminder — {text}'
                ack = f'I’ll remind you privately in {duration(delay)}.'
        if len(text) > 180 or len(item['text'].encode()) > 940:
            raise Usage('Please shorten the message to 180 characters or less.')
        item['expires'] = item['due'] + 7 * DAY
        self.save(self.items + [item])
        self.retry = 0
        return req.reply(ack) if kind == 'timer' else req.private(ack)

    def tick(self, bot, now):
        if not self.items:
            return
        if any(j['expires'] <= now for j in self.items):
            self.save([j for j in self.items if j['expires'] > now])
        if now < self.retry or not bot.active:
            return
        due = [j for j in self.items if j['due'] <= now and j.get('retry_at', 0) <= now]
        if not due:
            return
        # Wake on a join or new job. Check again on the 90s roster reconciliation.
        future = [max(j['due'], j.get('retry_at', 0)) for j in self.items if j not in due]
        self.retry = min([now + 90] + future)
        online = bot.online()
        for item in due:
            person = next((c for c in online if unescape(c['client_unique_identifier']) == item['uid']), None)
            if not person:
                continue
            mode, target = item['mode'], item['target']
            # Keep a late alarm private if the creator has left the original room.
            if (mode == 1 or now - item['due'] > 30 or
                    mode == 2 and (target != int(person['cid']) or target not in bot.rooms)):
                mode, target = 1, int(person['clid'])
            if bot.send(outgoing(mode, target, item['text'])):
                self.save([j for j in self.items if j is not item])
                self.retry = now + 1
            else:
                # Let another queued recipient through while this one is unreachable.
                self.save([j for j in self.items if j is not item] + [dict(item, retry_at=now+60)])
                self.retry = now + 1
            return
