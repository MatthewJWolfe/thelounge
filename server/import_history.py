"""Build a private, replaceable archive from a single authorized export."""
import json
from datetime import datetime, timezone
from pathlib import Path
from history import summary

def build(records,events):
    rows=[]
    stats={}
    archive={}
    for key,record in records.items():
        count=int(record['client_totalconnections'])
        if count<=0:
            continue
        uid=record['client_unique_identifier']
        if not uid or uid in archive:
            raise ValueError('Missing or duplicate legacy identity')
        archive[uid]=None
        rows.append((key,record['client_nickname'],count,int(record['client_lastconnected'])))
    starts={}
    for date,kind,key in sorted(events):
        if key not in records:
            continue
        stamp=datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp()
        if stamp<int(records[key]['client_created']):
            continue
        item=stats.setdefault(key,dict(last=0,count=0,seconds=0))
        if kind=='connected':
            starts.setdefault(key,[]).append(stamp)
        elif kind=='disconnected':
            item['last']=stamp
            if starts.get(key):
                item['seconds']+=stamp-starts[key].pop()
                item['count']+=1
    for (key,_,count,_),row in zip(rows,summary(rows,stats,{})):
        if row['measured']>count:
            raise ValueError('Session count exceeds database count')
        record=records[key]
        row['firstConnected']=int(record['client_created']) or None
        archive[record['client_unique_identifier']]=row
    return archive

if __name__=='__main__':
    import os
    os.umask(0o077)
    data=build(json.loads(Path('db.json').read_text()),json.loads(Path('events.json').read_text()))
    tmp=Path('legacy.tmp')
    tmp.write_text(json.dumps(data,separators=(',',':')))
    tmp.replace('legacy.json')
    print(len(data),'identities',sum(x['connections'] for x in data.values()),'connections',
          sum(x['measured'] for x in data.values()),'timed',sum(x['seconds'] or 0 for x in data.values()),'seconds')
