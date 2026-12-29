#!/bin/sh
set -eu
cd /opt/lounge-web
getent group 9987 >/dev/null || groupadd --gid 9987 lounge-ts-logs
getent passwd lounge-view >/dev/null || useradd --system --no-create-home --shell /usr/sbin/nologin lounge-view
getent passwd lounge-latency >/dev/null || useradd --system --no-create-home --shell /usr/sbin/nologin lounge-latency
install -d -m 0755 dist/rankings
install -m 644 server/lounge-* /etc/systemd/system/
if [ -f /etc/systemd/system/ts6-restore-roles.service ] && [ -f /root/ts6-roles/match.py ]; then
 install -D -m644 server/role-events.conf /etc/systemd/system/ts6-restore-roles.service.d/voice-events.conf
fi
systemctl daemon-reload
systemctl enable --now lounge-latency.socket
systemctl try-restart lounge-latency.service
systemctl enable --now lounge-rankings.path lounge-rankings.timer lounge-rankings.service
systemctl enable --now lounge-reader.socket lounge-view.service lounge-history.service lounge-channel-time.service
systemctl restart lounge-view.service
systemctl try-restart lounge-history.service
if systemctl is-active --quiet ts6-restore-roles.service; then
 systemctl restart ts6-restore-roles.service
fi
if ! docker container inspect lounge-web >/dev/null 2>&1; then
 docker run -d --name lounge-web --restart unless-stopped --network host --read-only --cap-drop ALL --cap-add NET_BIND_SERVICE --security-opt no-new-privileges --tmpfs /tmp -v lounge-certs:/data -v lounge-config:/config -v /opt/lounge-web/dist:/opt/lounge-web/dist:ro -v /opt/lounge-web/server/Caddyfile:/etc/caddy/Caddyfile:ro caddy@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0
fi
