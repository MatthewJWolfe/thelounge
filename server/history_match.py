"""Read-only TeamSpeak identity check. Only a private history index is updated."""
import base64
import hashlib
import json
import time
from history import ARCHIVE, LINKS


def match(entry, detail, archive):
    if entry.get('client_type')!='0' or not entry.get('client_database_id'):
        return None
    if entry['client_database_id']!=detail.get('client_database_id'):
        return None
    raw=detail.get('client_public_key_raw','').replace(r'\/','/')
    if not raw.isascii() or not 48<=len(raw)<=4096:
        return None
    # TeamSpeak public identity formats used by the two hosts.
    key=raw.encode('ascii')
    current=base64.b64encode(hashlib.sha256(key).digest()).decode()
    if any(row.get('client_unique_identifier','').replace(r'\/','/')!=current
           for row in (entry,detail)):
        return None
    legacy=base64.b64encode(hashlib.sha1(key).digest()).decode()
    return (current,legacy) if legacy in archive else None


def scan(run,archive,links,checked,path=LINKS):
    online=set()
    for entry in run('clientlist -uid'):
        if entry.get('client_type')!='0':
            continue
        uid=entry.get('client_unique_identifier','').replace(r'\/','/')
        if not uid:
            continue
        online.add(uid)
        if uid in links or uid in checked:
            continue
        details=run('clientinfo clid=%d'%int(entry['clid']))
        if not details:
            continue
        pair=match(entry,details[0],archive)
        if pair:
            current,legacy=pair
            if legacy in links.values():
                continue
            links[current]=legacy
            tmp=path.with_suffix('.tmp')
            tmp.write_text(json.dumps(links))
            tmp.replace(path)
        elif details[0].get('client_public_key_raw') and entry.get('client_database_id')==details[0].get('client_database_id'):
            checked.add(uid)
    checked.intersection_update(online)


def main():
    import roles as query
    archive=set(json.loads(ARCHIVE.read_text()))
    links=json.loads(LINKS.read_text()) if LINKS.exists() else {}
    checked=set()
    query.connect()
    try:
        scan(query.run,archive,links,checked)
        print('History scan complete:',len(links),'matched out of',len(archive),flush=True)
        while True:
            time.sleep(15)
            scan(query.run,archive,links,checked)
    finally:
        query.ssh.close()


if __name__=='__main__':
    main()
