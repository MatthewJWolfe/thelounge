"""Fixed-output helper. No HTTP, command arguments or user input."""
import json
import re
from collections import defaultdict

def decode(value):
    escapes = {'s':' ', 'p':'|', '/':'/', '\\':'\\'}
    return re.sub(r'\\(.)', lambda m: escapes.get(m[1],' '),value).strip()

def public(channels,clients):
    people=defaultdict(list)
    for row in clients:
        if row['client_type']=='0':
            people[row['cid']].append(decode(row['client_nickname']))
    rooms=[]
    for row in channels:
        name=decode(row['channel_name'])
        users=people.pop(row['cid'],[])
        spacer=re.match(r'^\[[*clr]?spacer[^\]]*\](.*)',name,re.I)
        if spacer:
            name=spacer[1].strip(' _-.')
            if not name and not users:
                continue
        rooms.append(dict(name=name or 'Other',users=users,heading=bool(spacer and not users)))
    if people:
        raise ValueError('Channel list changed')
    return rooms

if __name__=='__main__':
    import roles
    roles.connect()
    try:
        rooms=public(roles.run('channellist'), roles.run('clientlist'))
        print(json.dumps(rooms,separators=(',',':')))
    finally:
        roles.ssh.close()
