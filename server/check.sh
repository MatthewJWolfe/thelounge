set -e
curl --max-time 14 -fsS "$1/api/channels" | python3 -c 'import json,sys
rooms=json.load(sys.stdin)
stats=rooms[0].pop("server")
assert set(stats)=={"name","uptime","ping","loss","traffic","platform"} and len(stats["traffic"])==6
assert rooms and all(set(r)=={"name","users","heading","parent","default","icon","description","details"} and len(r["users"])==len(r["details"]) and all(isinstance(n,str) for n in r["users"]) for r in rooms)
print(len(rooms),"rows",sum(len(r["users"]) for r in rooms),"users")'
curl --max-time 14 -fsS "$1/api/channels?clients=1" | python3 -c 'import sys,json,re
rows=json.load(sys.stdin)
assert all(set(r)-{"profile"}=={"nickname","firstConnected","lastSeen","connections","seconds","online","loginOnly","measured"} and r["connections"]>0 for r in rows)
refs=[r["profile"] for r in rows if "profile" in r]
assert all(isinstance(k,str) and re.fullmatch("[a-f0-9]{24}",k) for k in refs)
assert len(refs)==len(set(refs)) and all("profile" in r for r in rows if r["online"])
print(len(rows),"clients",sum(r["connections"] for r in rows),"connections",sum(r["measured"] for r in rows),"timed",sum(r["connections"]!=r["measured"] for r in rows),"partial")'
