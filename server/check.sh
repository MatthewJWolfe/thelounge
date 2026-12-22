set -e
curl --max-time 14 -fsS "$1/api/channels" | python3 -c 'import json,sys
rooms=json.load(sys.stdin)
assert rooms and all(set(r)=={"name","users","heading","parent","default","icon","description","details"} and len(r["users"])==len(r["details"]) and all(isinstance(n,str) for n in r["users"]) for r in rooms)
print(len(rooms),"rows",sum(len(r["users"]) for r in rooms),"users")'
