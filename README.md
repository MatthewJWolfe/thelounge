# The Lounge

A minimalist TeamSpeak homepage with an on-demand, read-only channel viewer. Open https://ts.thelounge.to/#channels to see connected nicknames. The clock uses America/Toronto.

## Frontend

Serve dist/ as static files. There is no build step. The production API permits same-origin access and the private design preview. For local testing, use a same-origin mock endpoint with synthetic data and change the endpoint in site.js. Do not commit real presence data.

## Server

This installation expects Linux with systemd, Docker, Python and an existing host-local roles module under /root/ts6-roles. That private adapter provides connect(), run(command) returning escaped ServerQuery fields, and ssh.close(). Credentials and the adapter stay on the host. The privileged socket helper uses only the fixed channellist and clientlist commands. It never reads HTTP input. Only an unprivileged loopback service can open the reader socket. It caches sanitized results for eight seconds in memory. Caddy serves the assets and proxies the exact API path over HTTPS. No TeamSpeak management port is public.

For this host, install dist/ and server/ under /opt/lounge-web with root ownership and run sh server/install.sh as root for initial setup. The hostname must resolve to this machine and TCP 443 must be available. After frontend changes, update the contents of the mounted dist directory in place. Recreate the Caddy container to apply changes to the mounted configuration. Run sh server/check.sh https://ts.thelounge.to to verify the API and python3 -B server/test_roster.py to run offline checks.

Visitors see display names in all occupied rooms, including private rooms. The site does not publish chat, IP addresses or persistent client identifiers. Anyone with the URL can read the data. Search indexing is discouraged but external archiving is possible.

## Windows-style Channels tab

The viewer preserves server order, spacer lines, the default channel and nested rooms. The parent field points to a row in the current response. Each icon is a small PNG, encoded as base64. No user badges or chat history are served. The log lives only in the current browser tab.

After deploying or changing channel artwork, run the following on the voice host as root. Only assigned room PNGs are staged outside the public web root.

```sh
cd /root/ts6-roles
PYTHONPATH=. python3 -B /opt/lounge-web/server/sync_icons.py
```
