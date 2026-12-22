#!/bin/sh
# Upgrade the pre-Community Stats viewer in place, preserving Caddy's mount.
set -eu
umask 022
cd /opt/lounge-web
revision=91920a34a1af9277007ddc848e5bbff80311d901
base="https://raw.githubusercontent.com/MatthewJWolfe/thelounge/$revision"
existing="dist/viewer.css dist/clients.js dist/site.js dist/index.html"
files="dist/community.js $existing"

# Refuse to replace local edits or an already updated viewer.
test ! -e dist/community.js || { echo "Community Stats is already present." >&2; exit 1; }
sha256sum -c - <<'BEFORE'
7c9c2e354372061d591a1a273510a1fbe7bae3d5741a9fe76c5c80031baba82a  dist/index.html
2c42a83ad2d5c1f16608ce41327e072615f69ee350f7efef3209461cdfbd067a  dist/site.js
82ef8af2b673d90372840b883e90f78fa0bd0770cd1704b86071956acc69a001  dist/clients.js
c120877633c1352ed0d65fb079abadf19543e4524d7dc1c6c4b984dddefd5540  dist/viewer.css
BEFORE
stage=$(mktemp -d /root/community-stats.XXXXXX)
echo "Backup directory: $stage/backup"
mkdir "$stage/backup" "$stage/dist" "$stage/check"
cp -p $existing "$stage/backup/"
cat > "$stage/manifest" <<'AFTER'
05c6d8a88d8756fed3bc7bcaaff55854ee8f5ed1b58f91029b79d0f22ec831c5  dist/community.js
184e371939bc98aafe7b14e7ba489f7613241c4b6f4475f00936c410487b583f  dist/viewer.css
e8d5bd0ef13bacb63611806ca1e6339fdb64062fd6db8c24f1147c50c4f36475  dist/clients.js
4b687c7661b1cc55157414ec9886e6046e80a63c700a41676a02151fd792b7fa  dist/site.js
12d85601969da3df42255d8359b5afafee21590c7ada0d6993b24209bd2c304e  dist/index.html
AFTER
for f in $files; do
    curl -fsS --retry 2 --max-time 30 "$base/$f" -o "$stage/$f"
done
(cd "$stage" && sha256sum -c manifest)

rollback() {
    trap - EXIT HUP INT TERM
    echo "Update failed. Restoring the previous viewer." >&2
    for f in $existing; do
        cp -p "$stage/backup/${f##*/}" "$f.next"
        mv -f "$f.next" "$f"
    done
    rm -f dist/community.js dist/community.js.next
    exit 1
}
trap rollback EXIT
trap 'exit 1' HUP INT TERM
# Make the new entry point visible last.
for f in $files; do
    install -m 0644 "$stage/$f" "$f.next"
    mv -f "$f.next" "$f"
done
mkdir "$stage/check/dist"
for f in $files; do
    curl -fsS --retry 2 --max-time 15 "https://thelounge.to/${f#dist/}" -o "$stage/check/$f"
done
(cd "$stage/check" && sha256sum -c "$stage/manifest")
sh server/check.sh https://thelounge.to
trap - EXIT HUP INT TERM
echo "Community Stats is live."
