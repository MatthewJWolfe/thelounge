"""Fixed-output helper. No HTTP, command arguments or user input."""
import json, base64
from pathlib import Path
import re
from collections import defaultdict

def decode(value):
    escapes = {'s':' ', 'p':'|', '/':'/', '\\':'\\'}
    return re.sub(r'\\(.)', lambda m: escapes.get(m[1],' '),value).strip()

ICONS=Path(__file__).resolve().parent / 'badges'

def icon(row):
    number=int(row.get('channel_icon_id',0)) & 0xffffffff
    if not number:
        return ''
    file=ICONS / f'icon_{number}'
    try:
        if file.is_symlink() or not file.is_file():
            return ''
        with file.open('rb') as f:
            raw=f.read(8193)
        if len(raw)<=8192 and raw.startswith(b'\x89PNG\r\n\x1a\n'):
            return base64.b64encode(raw).decode('ascii')
    except OSError:
        pass
    return ''

def public(channels,clients):
    people=defaultdict(list)
    for row in clients:
        if row['client_type']=='0':
            people[row['cid']].append(decode(row['client_nickname']))
    rooms=[]
    indices={row['cid']:i for i,row in enumerate(channels)}
    for row in channels:
        name=decode(row['channel_name'])
        users=people.pop(row['cid'],[])
        spacer=re.match(r'^\[[*clr]?spacer[^\]]*\](.*)',name,re.I)
        if spacer:
            name=spacer[1].strip(' _-.')
        rooms.append(dict(name=name or ('Other' if users else ''), users=users,
                          heading=bool(spacer and not users), parent=indices.get(row.get('pid'),-1),
                          default=row.get('channel_flag_default')=='1', icon=icon(row)))
    if people:
        raise ValueError('Channel list changed')
    return rooms

if __name__=='__main__':
    import roles
    roles.connect()
    try:
        rooms=public(roles.run('channellist -icon -flags'), roles.run('clientlist'))
        print(json.dumps(rooms,separators=(',',':')))
    finally:
        roles.ssh.close()
