"""Map live group membership to ordered, public viewer badges."""
from roster import decode,icon

BUILTINS={100,200,300,400,500,600}
FALLBACKS={
    ('channel','Channel Admin'):'100',
    ('channel','Operator'):'200',
    ('channel','Voice'):'600',
    ('server','Server Admin'):'500',
    ('server','Member'):'member',
    ('server','Mod'):'moderator',
}


def catalog(servers,channels,rooms):
    result={'channel':{},'server':{}}
    mod_icon=next((icon(r) for r in rooms if decode(r['channel_name'])=='Mod Bunker'),'')
    for scope,rows,key in [('server',servers,'sgid'),('channel',channels,'cgid')]:
        for row in rows:
            if row.get('type')!='1':
                continue
            name=decode(row['name'])
            number=int(row.get('iconid',0)) & 0xffffffff
            art=FALLBACKS.get((scope,name))
            png=''
            if number in BUILTINS:
                art=str(number)
            elif number:
                png=icon({'channel_icon_id':number})
                art=art or scope
            if art=='moderator':
                png=png or mod_icon
                art='server'
            if not art:
                continue
            badge=dict(scope=scope,name=name,art=art)
            if png:
                badge['png']=png
            gid=row[key]
            result[scope][gid]=(int(row.get('sortid',0)) or int(gid),int(gid),badge)
    return result


def for_client(client,groups):
    channel=groups['channel'].get(client.get('client_channel_group_id'))
    ids=set(client.get('client_servergroups','').split(','))
    servers=sorted(groups['server'][i] for i in ids if i in groups['server'])
    return ([channel[2]] if channel else [])+[r[2] for r in servers]
