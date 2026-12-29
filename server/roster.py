"""Fixed-output helper. No HTTP, command arguments or user input."""
import json, base64
from pathlib import Path
import re
import secrets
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

import sqlite3
import time
import math

DB='file:/var/lib/docker/volumes/teamspeak-data/_data/tsserver.sqlitedb?mode=ro'
PRIVATE=re.compile(r'(?i)\b(?:pass(?:word|wort|wd|code)?|pw|pwd|token|secret|api[_ -]?key|privilege[_ -]?key)\b|\b(?:\d{1,3}\.){3}\d+\b|[\w.+-]+@[\w.-]+\.\w+|[?&](?:key|auth|signature)=')
IMAGE=re.compile(r'\[img\]https?://[^\s\[\]]+\[/img\]',re.I)

def clean(text):
    if PRIVATE.search(text):
        # A legacy channel contains connection credentials. Never send these to browsers.
        images=[s for s in IMAGE.findall(text) if not PRIVATE.search(s)]
        return '\n'.join(images+['[Private connection details omitted]'])
    return text.strip()

def descriptions():
    db=sqlite3.connect(DB,uri=True,timeout=1)
    try:
        return {str(i):clean(d) for i,d in db.execute(
            "SELECT id,value FROM channel_properties WHERE server_id=1 AND ident='channel_description' AND length(value)>0")}
    finally:
        db.close()

def status(r):
    if r.get('client_away')=='1':
        return 'away'
    if r.get('client_output_muted')=='1' or r.get('client_outputonly_muted')=='1' or r.get('client_output_hardware')=='0':
        return 'deafened'
    if r.get('client_input_muted')=='1' or r.get('client_input_hardware')=='0':
        return 'muted'
    return 'active'

# ISO 3166-1 alpha-2 plus XK (Kosovo). Unknown and proxy markers have no flag.
COUNTRIES=frozenset("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ
BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR
CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR
GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU
ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ
LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ
MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF
PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI
SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR
TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS XK YE YT ZA ZM ZW
""".split())

def country_code(r):
    value=r.get('client_country')
    if isinstance(value,str) and len(value)==2 and value.isascii():
        code=value.upper()
        if code in COUNTRIES:
            return code
    return ''

def number(value):
    try:
        n=float(value)
        return n if math.isfinite(n) and n>=0 else None
    except (TypeError,ValueError):
        return None

class Sessions:
    """Reader-local references. Only the random value leaves the reader."""
    def __init__(self):
        self.active={}

    def notify(self,line):
        # A handle can be reused between sweeps, even in the same second.
        if line.startswith(b'notifyclientleftview '):
            for sid in re.findall(rb'(?:^|[ |])clid=(\d+)',line):
                self.active.pop(sid.decode(),None)

    def assign(self,clients):
        current={}
        for row in clients:
            if row['client_type']!='0':
                continue
            sid=row['clid']
            key=(row['client_database_id'],row.get('client_lastconnected'))
            previous,ref=self.active.get(sid,(None,None))
            if previous!=key:
                ref=secrets.token_hex(16)
            current[sid]=(key,ref)
            row['session']=ref
        self.active=current

def loss_percent(value):
    # The directional connection fields are fractions. Zero is a real reading.
    fraction=number(value)
    return fraction*100 if fraction is not None and fraction<=1 else None

def metrics(r):
    connected=number(r.get('connection_connected_time'))
    if connected is None and number(r.get('client_lastconnected')):
        connected=max(0,time.time()-int(r['client_lastconnected']))*1000
    result=dict(state=status(r),connected=connected,idle=number(r.get('client_idle_time')),
                ping=number(r.get('connection_ping')),
                loss=[loss_percent(r.get('connection_'+direction+'_packetloss_total'))
                      for direction in ('server2client','client2server')])
    if r.get('session'):
        result['session']=r['session']
    country=country_code(r)
    if country:
        result['country']=country
    if r.get('profile'):
        result['profile']=r['profile']
    if r.get('badges'):
        result['badges']=r['badges']
    # Report directions relative to the client.
    result['traffic']=[[number(r.get('connection_'+key.format(d))) for d in ('sent','received')]
        for key in ('packets_{}_total','bytes_{}_total','bandwidth_{}_last_second_total',
                    'bandwidth_{}_last_minute_total','filetransfer_bandwidth_{}')]
    return result

def details(roles,clients):
    # Fixed numeric local commands only. The HTTP client cannot specify the query.
    # Avoid the wrapper's 700ms pause per command by reading each response through its terminator.
    end=time.monotonic()+3
    stream=roles.ch
    stream.settimeout(1)
    buf=b''
    for r in clients:
        if r['client_type']!='0' or time.monotonic()>end:
            continue
        stream.sendall(('clientinfo clid=%d\n'%int(r['clid'])).encode())
        while True:
            match=re.search(rb'(?:^|[\n\r])error id=(\d+) [^\r\n]*[\r\n]',buf)
            if match:
                break
            packet=stream.recv(65536)
            if not packet or len(buf)>131072:
                return
            buf+=packet
        fields=dict(x.split('=',1) for x in buf[:match.start()].decode().split() if '=' in x)
        buf=buf[match.end():]
        if match[1]==b'0' and fields.get('client_database_id')==r.get('client_database_id'):
            r.update({k:v for k,v in fields.items() if k.startswith('connection_') or k=='client_outputonly_muted'})

def public(channels,clients,descs=None):
    info=defaultdict(list)
    people=defaultdict(list)
    for row in clients:
        if row['client_type']=='0':
            info[row['cid']].append(metrics(row))
            people[row['cid']].append(decode(row['client_nickname']))
    rooms=[]
    indices={row['cid']:i for i,row in enumerate(channels)}
    for row in channels:
        name=decode(row['channel_name'])
        users=people.pop(row['cid'],[])
        spacer=re.match(r'^\[[*clr]?spacer[^\]]*\](.*)',name,re.I)
        if spacer:
            name=spacer[1].strip(' _-.')
        rooms.append(dict(name=name or ('Other' if users else ''), users=users,details=info[row['cid']],
                          description=(descs or {}).get(row['cid'],''),
                          heading=bool(spacer and not users), parent=indices.get(row.get('pid'),-1),
                          default=row.get('channel_flag_default')=='1', icon=icon(row)))
    if people:
        raise ValueError('Channel list changed')
    return rooms

def server_stats(row):
    # Totals are from the server's perspective, so received means In.
    traffic=[[number(row.get('connection_'+key.format(d))) for d in ('received','sent')]
             for key in ('packets_{}_total','bytes_{}_total','bandwidth_{}_last_second_total',
                         'bandwidth_{}_last_minute_total','filetransfer_bandwidth_{}',
                         'filetransfer_bytes_{}_total')]
    return dict(name=decode(row.get('virtualserver_name','The Lounge')),
                platform=decode(row.get('virtualserver_platform','')),
                uptime=number(row.get('virtualserver_uptime')),
                ping=number(row.get('virtualserver_total_ping')),
                loss=number(row.get('virtualserver_total_packetloss_total')),traffic=traffic)

if __name__=='__main__':
    import roles
    roles.connect()
    try:
        channels=roles.run('channellist -icon -flags')
        server=server_stats(roles.run('serverinfo')[0])
        clients=roles.run('clientlist -voice -times -away -country')
        Sessions().assign(clients)
        try:
            details(roles,clients)
        except (OSError,ValueError,EOFError):
            pass
        try:
            descs=descriptions()
        except sqlite3.Error:
            descs={}
        rooms=public(channels,clients,descs)
        if rooms:
            rooms[0]['server']=server
            try:
                from history import history
                rooms[0]['history']=history(DB,clients)
            except (OSError,sqlite3.Error,ValueError,KeyError,ImportError):
                pass
        print(json.dumps(rooms,separators=(',',':')))
    finally:
        roles.ssh.close()
