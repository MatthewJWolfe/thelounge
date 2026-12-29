# The Lounge

A single-page, read-only TeamSpeak viewer. Open https://thelounge.to/ to see connected nicknames. The clock uses America/Toronto.

## Frontend

Serve dist/ as static files. There is no build step. The production API permits same-origin access and the private design preview. For local testing, use a same-origin mock endpoint with synthetic data and change the endpoint in site.js. Do not commit real presence data.

## Server

This installation expects Linux with systemd, Docker, Python and an existing host-local roles module under /root/ts6-roles. That private adapter provides connect(), run(command) returning escaped ServerQuery fields, and ssh.close(). Credentials and the adapter stay on the host. The socket helper subscribes to local server and channel events and issues fixed read-only queries. It never reads HTTP input. Only an unprivileged loopback service can open the reader socket. It shares one sanitized feed among active tabs. Caddy serves the assets and proxies the exact API path over HTTPS. No TeamSpeak management port is public.

For this host, install dist/ and server/ under /opt/lounge-web with root ownership and run sh server/install.sh as root for initial setup. Both thelounge.to and ts.thelounge.to must resolve to this machine. TCP 443 serves HTTPS and TCP 80 redirects to HTTPS. After frontend changes, update the contents of the mounted dist directory in place. Recreate the Caddy container to apply changes to the mounted configuration. Run sh server/check.sh https://ts.thelounge.to to verify the API and python3 -B server/test_roster.py to run offline checks.

Visitors see display names and available TeamSpeak country codes for connected users in all occupied rooms, including private rooms. The site does not publish chat, IP addresses or persistent client identifiers. Anyone with the URL can read the data. Search indexing is discouraged but external archiving is possible.

## Windows-style Channels tab

The viewer preserves server order, spacer lines, the default channel and nested rooms. The parent field points to a row in the current response. Each icon is a small PNG, encoded as base64. The tree shows group icons beside online users. The viewer excludes personal account badges and chat history. The viewer opens with up to 40 recent server events. Clear log only clears the current display.

The live stream sends separate activity events to connected viewers. Joins, moves, departures and moderation use voice notifications, with the roster as a fallback. The reader compares names, effective voice state, visible group badges and channel metadata between snapshots. It only names a moderator who is a known voice client. Neither chat nor custom reasons are included. Times are shown in Toronto time. The reader runs continuously, even with no viewers. It atomically replaces /var/lib/lounge-history/activity.json with at most 40 sanitized messages and timestamps. At first installation the reader uses available voice connection and disconnection logs with current Client List names. Earlier channel moves and status changes cannot be reconstructed. The reader resumes from the saved file on restart. Events during reader downtime may be missed.

A new or reconnected stream starts with a recent event containing the current list and then sends activity events with new lines. The browser replaces the list on replay and appends new events in order. Snapshot-only browsers can request /api/channels?activity=1. The activity feed is public to anyone with the site URL.

After deploying or changing custom channel or group artwork, run the following on the voice host as root. The script stages assigned PNGs outside the public web root.

```sh
cd /root/ts6-roles
PYTHONPATH=. python3 -B /opt/lounge-web/server/sync_icons.py
```

## Connection info and descriptions

The country flag after the nickname in the Connection Info title comes from TeamSpeak's `client_country` field on the live voice session. Hover over it to see the country name. Unknown or missing codes leave the title unchanged. The viewer performs no separate location lookup and stores no country history.

The local `dist/country-flags.webp` sprite uses a 26 × 26 grid. The first letter selects the row and the second selects the column, with A at zero. Each 32 × 24 flag has a two-pixel gutter on each side and displays at half size. The source is the intl-tel-input v25.3.1 high-resolution flag sprite, supplemented by flag-icons v7.10.0 for AQ, BV, GS, HM, PN, TF and UM. See `dist/country-flags-LICENSE.txt` for credits and licenses.

Select a user to see connection time, idle time and traffic. The icon after the client name shows Away, Deafened, Muted or Active, in that order of priority. Hover over the icon to read its meaning. Time counters advance locally between updates. Connection Info prefers the individual Ping from ServerQuery. Packet loss appears only when ServerQuery supplies it for that session. In means server to client and Out means client to server. A dash marks a missing direction when the other is available. Server averages appear in Server Connection Info.

On the production site, opening Client Connection Info for a live user without a native ping requests an ICMP estimate from the server. An approximation sign means a router or VPN may be answering on behalf of the client. N/A means no reading is available. Each explicit opening or switch to another client requests at most one reading. The value stays fixed while the window is open. Restoring a minimized window, returning to a tab, receiving a roster update or waiting longer never triggers another check. Close and reopen the window to request a fresh reading. Viewing the tree, Client List, Client Stats or Server Info alone sends no echoes.

The browser posts only a temporary session reference to `/api/channels?ping=1`. The existing reader forwards a separate in-memory session map over a local socket. Only the root-owned reader can provide destinations. The API and reader keep their loopback restrictions. The worker validates public addresses, reuses results and timeouts for 10 seconds across visitors to prevent duplicate echoes. That cooldown starts no timers or follow-up pings. It returns the median of up to five successful readings from the last minute, or no value when the latest attempt fails. No ping history is saved. The worker never schedules background checks.

For installation, use the Ubuntu `iputils-ping` package and run `server/install.sh` as described above. The worker uses a separate non-login account and the system ping executable. The systemd socket activates the worker when the reader connects. Disabling `lounge-latency.socket` and stopping `lounge-latency.service` leaves the rest of the viewer functional. Run `python3 -B -m unittest discover -s server -p 'test_latency*.py'` to check the worker and API with simulated traffic.

The reader assigns each live voice connection a random, temporary `session` reference in the corresponding `details` entry. Connection Info follows that reference through nickname changes and channel moves even when Client Stats is unavailable. Disconnecting or restarting the reader retires the reference. If the viewer cannot identify one connection, it hides the metrics. Run `node --test tests/selection.test.cjs` and `python3 -B -m unittest discover -s server` for offline checks.

The socket reader uses fixed server queries, numeric client handles from the live roster, and read-only access to channel descriptions in the local SQLite volume. No client IP, stable client ID, or away message is included in the response. Session timing and traffic counters are public. Descriptions of all channels including private lounges are public. Do not store secrets in them. A basic filter suppresses apparent connection details but cannot detect every sensitive string.

The browser renders a subset of BBCode with DOM nodes. External images are fetched on opening a channel with no referrer, via HTTPS from the hosts permitted by both dist/info.js and server/Caddyfile. Other image links remain clickable. Keep the host lists synchronized. To apply Caddyfile changes on an existing instance, update the bind-mounted file in place and restart only lounge-web.

## Viewer windows

Use the header to copy the voice server address. The header and live status footer stay visible even when a window is maximized. Drag a title bar to move a window, drag an edge or corner to resize, and double-click the title bar to maximize or restore. The windows are independent and can stay open together. Open Server Connection Info from the server row, Server Info button, or Connections menu. The Community Stats button beside Close opens the same window as View → Community Stats. Its counters use the existing serverinfo query and report received traffic under In and sent traffic under Out. The public response includes only allowlisted metrics on the first row. The license label reflects the host's verified startup log and should be updated if its license changes.

TeamSpeak artwork is served locally from dist/teamspeak.png, sourced from the [provided forum image](https://discourse-forums-images.s3.dualstack.us-east-2.amazonaws.com/original/2X/2/269d8bb30efc4bdf5c99f1f27c2aeadc1ca2fa5d.png).

Drag the divider above the activity feed to change its height. Double-click the divider or press Enter while it has focus to reset. Up and Down adjust the height by one line. The browser remembers the preferred height and keeps room for the channel tree when the viewer shrinks.

## Bot Commands

Open Tools → Bot Commands to browse the command reference. Filter by category or search names, descriptions and examples. Select any example to copy it, then paste it into the appropriate TeamSpeak chat. Copying an example never sends a message. The reference runs entirely in the browser and works when the live roster is unavailable.

Keep dist/commands.js in sync with server/bot_commands.py. Run `node --test tests/commands.test.cjs` to check command coverage, examples, filtering and clipboard behavior.

## Client List

Select Client List next to Server Info above the channel tree. Drag the right edge of any header to resize its column or double-click to fit the visible results. With a divider focused, use Left and Right to resize or Enter to fit. Widths are saved in this browser. Reset columns restores the automatic layout.

Anyone can search the combined voice history from both servers, including offline clients. The viewer fetches /api/channels?clients=1 while the window is open. Nicknames and connection counts come from the TeamSpeak database. Last seen uses Toronto time and falls back to the last login when a disconnect is unavailable. Lifetime time sums completed sessions in the retained logs and active session durations. A ≥ marks incomplete coverage. Hover over a total for the number of sessions timed. First connected uses the earliest recorded client creation date. The client list includes imported offline identities and adds their connection counts to verified returning clients. The old server’s login records cover a longer period than its retained session logs.

The existing socket reader uses supplementary group 9987 to read this host’s TeamSpeak logs. Check the volume and group ownership before installing elsewhere. It saves private numeric aggregates and log offsets in /var/lib/lounge-history/totals.json on refresh. Preserve that state across log rotation and deployments. Run python3 -B -m unittest discover -s server for offline tests.

### One-time history import

Keep exports outside the repository and web root. Run server/import_history.py from a private directory containing db.json (records by legacy database ID with client_unique_identifier, client_nickname, client_created, client_lastconnected and client_totalconnections) and events.json (UTC timestamp, event type and legacy ID triples). Install the resulting legacy.json under /var/lib/lounge-history with mode 0600 and root ownership. Replace the archive as a unit to avoid double counting. Never append it to totals.json.

### Automatic history matching

The history and role services each subscribe to TeamSpeak server events on their own local SSH session. They check connected users once after subscribing and again on voice joins, including guests. ServerQuery joins and disconnects do not trigger checks. A whoami command keeps each idle session open every four minutes. If the connection fails, systemd restarts the affected listener and the initial check covers users still online. The viewer maintains one query connection independently of browser traffic.

The role service override loads the existing host-private match.scan(seen) policy. The independent lounge-history.service uses clientlist -uid and clientinfo to check identities. It verifies that the live identity and database ID agree with the public key before linking an archived identity. Clients must use their original identity and be connected during a check. Nicknames never determine matches.

The service stores current-to-legacy identity links privately in /var/lib/lounge-history/links.json. Back up that file with legacy.json and totals.json. Restart lounge-history.service after replacing the archive. Its links survive server restarts and changes to local numeric client IDs. The public viewer merges the statistics when it reads the data and never receives the identity keys. Permission restoration runs independently, with its own roster and state. The history service does not assign groups or change TeamSpeak counters.

## Live presence

Visible tabs receive server-sent events at /api/channels?events=1. The browser closes the stream when hidden and reconnects on return. If streaming fails, it requests a snapshot and retries. Caddy must forward the stream without buffering. The loopback API allows up to 128 simultaneous streams and keeps one shared reader connected independently of browser traffic. The client history is available separately and is excluded from the stream.

Join, departure and move notifications trigger an immediate roster update. This server does not offer an audio event subscription. While users are online, one shared clientlist query checks mute, output mute and away flags about every 1.25 seconds when idle. Each sweep requests details for just one client in rotation. A full refresh every 15 seconds reconciles metadata, connection statistics and missed events.

The four local listeners share a ServerQuery command budget. All use the same read-only query_pace.py inode as an advisory lock. Leave at least 420 ms between commands and serialize initial connections, including the adapter’s server selection. Deploy that module before restarting the listeners. The viewer backs off to one reconnect attempt per minute during repeated failures. Browser requests only read the shared cache. Run curl -N 'https://thelounge.to/api/channels?events=1' to inspect the live feed.

## Viewer icons

The original artwork comes from [Teamspeak 3 Default by _ezmana](https://tsicons.com/detail/teamspeak-3-default#icons). The file dist/ts-default.png contains the original 16×16 PNG pixels in one horizontal strip. The viewer keeps its separately provided TeamSpeak logo, The Lounge branding and live channel badges.

The strip uses the following 16x16_ names from left to right.

server_green, channel_green_subscribed, default, player_off, input_muted, output_muted, away, channel_chat, channel_collapse_all, channel_expand_all, find, check_update, permissions_clients, myts_account_offline, info, down, listview, channel_green

## Group icons

Each online user has a right-aligned row of icons. The effective channel group appears first, followed by server groups in sort order. Hover for the scope and group name. The live feed checks membership during the usual voice status check and reloads group definitions every 15 seconds. It sends only the label, scope and artwork for visible groups. It never grants permissions.

Configured icons take precedence. Viewer-only defaults use The Lounge’s Mod Bunker shield for Mod, the TSIcons client symbol for Member, and standard TeamSpeak shields for Channel Admin, Operator, Voice and Server Admin. Guests without an assigned icon have no badge. The group-icons.png strip contains [TeamSpeak group icons 100 through 600](https://github.com/planetteamspeak/ts3phpframework/tree/master/images/viewer) followed by the channel and server group symbols from the same TSIcons collection as the other viewer controls. See dist/group-icons-LICENSE.txt.

## View → Community Stats

The draggable window shares the Client List request and the live channel stream. It shows current occupancy, distinct client identities seen in the past 7 and 30 rolling days, and combined totals across both servers. New clients are grouped by the Toronto calendar year of each identity’s first known connection. Missing dates and untimed sessions are excluded from the corresponding rankings. The recorded time caption shows how many connections have duration data. Run node --test tests/community.test.cjs to check these calculations.

Select **History** for daily, weekly, monthly and yearly graphs in Toronto time. The latest page ends today. Connections count starts. Time connected adds each session’s recorded time, so two users connected for an hour contribute two hours. Unique users counts each Client List identity present during a period once, including sessions that span midnight. The total counts distinct identities across the whole displayed range. Users with the same nickname remain separate unless linked by verified identity. Undated lifetime data stays in Overview.

The loopback API builds /api/channels?community=1 on demand from the existing merged snapshot, once per revision shared across viewers. It returns aggregate dates, counts and seconds without profile references or nicknames. No additional TeamSpeak queries are required.

The ranking columns support the same drag, double-click, keyboard and reset controls as the Client List. Widths persist when the ranking metric changes.

## Client Stats

Channels and Shared time each remember their own column widths in the browser. Use the right edge of a header to resize or double-click to fit. Reset columns affects only the selected table. Connected time displays measured sessions in days, hours and minutes. The coverage line indicates how many sessions were timed.

Open **Client List** and select any nickname to see **Client Stats**. The window shows connection history, including timing coverage, for online and offline clients. An archived identity without a verified match shows only the imported history. A verified returning client gets merged connection totals alongside the channel activity recorded on the current server. Online clients also have a **Client Stats** button in Connection Info. The Channels tab lists observed visits and cumulative connected time. The Shared time tab shows overlap by nickname across all channels, including private lounges. Each person in a group accrues one second of time with others per second. Two different peers can each accrue one second of shared time during the same second. These are connection durations and include muted, idle and away time.

The lounge-channel-time.service listener subscribes to server and channel events using the host-local adapter. It runs independently of site traffic. A one-minute roster check recovers missed events and checkpoints the totals. When tracking starts, each occupied room counts as an initial visit. No time is inferred before observation or during collector downtime. The old server history does not populate channel totals.

The service atomically replaces /var/lib/lounge-history/channel-time.json with mode 0600. Back this file up with the other history files. It holds numeric membership for current connections, per-room totals, per-pair totals across rooms, and tracking timestamps. It does not retain individual movements or pair-by-room records. Direct Channel Admin assignments and nicknames are read from the current server database.

Anyone with access to the site can view these statistics for online and offline clients. The viewer uses randomly generated temporary references for /api/channels?stats=… . Connection Info follows a live session. Client List follows the database identity across disconnects for the lifetime of the reader process. Nicknames are display labels only. The loopback service serves only references in the latest snapshot. It never passes a browser parameter to ServerQuery or SQLite. Restart lounge-view.service to reload the API and socket reader after updates. Enable lounge-channel-time.service before publishing the new frontend.

## Client Stats history

Choose History in Client Stats to chart connections or time connected. The chart starts on the client's latest recorded period. Use the arrows to page through 7 days, 8 Monday-based weeks, 12 months or 5 years. Select a bar for its exact value, or use the arrow keys while a bar has focus. Dates use America/Toronto. A session counts once when it starts. Its duration is divided at local midnight, including daylight-saving changes. Active sessions contribute time on each viewer refresh.

The reader keeps incremental daily totals in /var/lib/lounge-history/daily.json, separately from lifetime totals. To backfill the legacy series, run python3 -B /opt/lounge-web/server/timeline.py as root from the private directory containing the authorized db.json and events.json export. It validates the export against legacy.json before writing legacy-days.json in the private state directory. Preserve these files across deployments. The API sends daily counts and seconds only with the selected profile. The browser receives no identity keys or raw connection logs. Old-server records follow the verified identity links. Clients known only to the old server can open History without channel statistics.

Only timestamped events contribute to the graph. Lifetime totals can exceed chart coverage when older logs are unavailable. The client stats window reports coverage for each metric. A blank period means there was no recorded value for that period.

## TeamSpeak chat bot

Use `!roll` or `!roll 100` in server chat or an occupied voice channel's text chat to roll from 1 through 100. Choose a positive whole number up to 9223372036854775807 as the maximum. For example, `!roll 6` gives each number from 1 through 6 an equal chance. Replies name the sender and stay in the originating chat. Normal TeamSpeak chat permissions apply. The public website is read-only.

Each draw combines a fresh Intel RDSEED sample exposed by the AWS host with independent operating system randomness. For `!roll N`, rejection sampling selects a value from 0 through N − 1 and the bot adds 1 to the result. The bot refuses a roll if it cannot obtain hardware entropy. It does not send player data to a randomness provider.

The server and default channel listener is named `lounge bot`. Each other listener uses the channel name followed by ` bot` and follows channel renames. Names over 30 characters are shortened in the middle. If a nickname is taken, the listener adds the channel ID before the suffix.

The bot uses the existing local adapter and shared query pacing. A primary session follows server chat and the default channel. Join and move events trigger a listener in each additional occupied room. A newly occupied channel can take a few seconds to attach. Empty rooms are released after a short grace period. A 90-second membership check recovers missed events. The service accepts one command per client every two seconds and up to eight per six seconds across all chats. It discards ordinary messages and writes no chat contents to its own logs.

For this x86-64 deployment, install the Python files and compile the helper in the same server directory with `gcc -O2 -Wall -Wextra -Werror -mrdseed -shared -fPIC -nostdlib -Wl,-z,relro,-z,now -s -o roll_seed.so roll_seed.c`. Use a compatible build machine if the production machine has no compiler. The local-only ServerQuery connection limit is 32 to accommodate the listeners and existing services. No extra network ports are needed. Run the private two-session check from /root/ts6-roles with `PYTHONPATH=/root/ts6-roles python3 -B /opt/lounge-web/server/lounge_bot.py --self-test`. Install server/lounge-bot.service under /etc/systemd/system, reload systemd and enable it with `systemctl enable --now lounge-bot.service`. Stop just the bot with `systemctl disable --now lounge-bot.service`.

### Chat command guide

Use `!help` for the list or `!help teams` for an example. Commands work in server chat, occupied channel chat and private chat with a bot. Your original message is visible to everyone in the chat where you type it. **DM a bot for private input**, especially for messages and reminders. A private reply may come from `lounge bot`. Captain actions sent by DM for a server draft update the shared server chat.

| Example | Result |
| --- | --- |
| `!pick`, `!captains` | Choose one player or two distinct captains. |
| `!teams 2` | Shuffle and divide into teams whose sizes differ by at most one. Defaults to two. |
| `!ready` | Start or answer a 60-second check in a shared chat. Each person counts once. |
| `!countdown 10` | Announce a countdown, the last three seconds and GO. Accepts 1–60 seconds and defaults to 5. |
| `!rolloff` | Roll 0–100 for each player and rank the results. |
| `!stats`, `!stats Ada` | Private connection count, known duration, coverage, first connection and online status. |
| `!seen Ada` | Private online status or latest known disconnect or login in Toronto time. |
| `!duo Ada` | Private total shared voice time with Ada across all channels since tracking started. |
| `!ping`, `!uptime`, `!server` | Server average latency, TeamSpeak uptime or a summary including voice occupancy. |
| `!afk`, `!back` | Announce availability and opt out of or into games for this session. These leave your channel and native Away status unchanged. |
| `!timer 5m pizza` | Chat alarm with an optional label. A late alarm or one for a room you left goes to you privately. |
| `!remind 2h take a break` | Personal reminder by direct message, including when you return after it was due. |
| `!tell Ada hello`, `!tell "Ada Lovelace" hello` | Send privately to the player online with that nickname or the first person who connects with it. Quote names with spaces. |

In server chat, `!pick`, `!teams`, `!captains`, `!rolloff` and `!ready` include available players across all voice channels, regardless of server group. Channel games and private draws stay in your voice channel. Each identity counts once. Bots, players marked Away or `!afk`, and players in the AFK channel are excluded.

A server ready check is shared across rooms. Reply with `!ready` in server chat or DM it to a bot if you cannot post there. The final result goes to server chat. Channel ready checks run independently and require a reply in that channel.

Game commands never move users or modify permissions. A countdown can skip late ticks when TeamSpeak is busy. AFK flags, countdowns and ready checks clear on bot restart. Ranked drafts and pending scores persist.

Stats reuse the viewer's read-only checkpoints and verified history links. Stats commands require an unambiguous, exact nickname match and ignore case.

`!tell` matches the full nickname, ignoring case. It works even for first-time visitors and names shared by several past users. Anyone using the nickname can receive the message. Once a player matches, the bot reserves the message for that identity through retries, restarts and renames. Earlier messages already addressed to an identity keep their original recipient. DM the bot to keep the command itself out of public chat.

Timer and reminder durations accept seconds by default or suffixes s, m, h and d up to 30 days. Use `!timer cancel`, `!remind cancel` or `!tell cancel` to cancel all your pending items of that kind. Each person can have five of each pending. Messages and labels are limited to 180 characters. The service stores pending text, nicknames and identity keys in a root-only local file at /var/lib/lounge-bot/pending.json. Keep it private. Entries survive restarts and are removed on successful submission to TeamSpeak or seven days after becoming due. Delivery is best effort and does not confirm that a user read the message.

### Ranked captain drafts

1. Start `!draft Rocket League` in channel chat for that room, or in server chat for all available players across rooms. This includes everyone present except bots, Away clients, players marked `!afk` and people in the AFK room. Each TeamSpeak identity counts once. Sit out with `!afk` **before** the draft starts.
2. The bot chooses random captains for A and B. To specify them, use `!draft Rocket League | Ada | Bob B` with two unique, exact nicknames. `!captains Rocket League` also starts a ranked draft. Bare `!captains`, `!pick` and `!teams 2` still run quick, unranked selections.
3. The bot lists each team's captain first, shows game-specific Elo, and prompts the next captain. Use `!pick Cal` or `!pick #3`. Numbers stay fixed throughout the draft. Captains pick in the repeating order A, B, B, A. The last available player joins automatically. With two or three players the bot can finish the teams immediately. With an odd roster, one team has one more player.
4. Use `!match` for a private status update. Team assignments stay fixed through moves and reconnects. Enter captain actions in the original chat. For a server draft, captains can also DM a bot and the update goes to server chat.
5. After playing, either captain submits `!result A`, `!result B`, `!result draw` or `!result 13-9` (A's score first). The other captain types `!confirm 12` or `!dispute 12`, replacing 12 with the match ID. A dispute clears the proposal so either captain can correct it. Only confirmation records the match and updates everyone’s Elo.
6. A **Server Admin** can use `!cancel` in the original chat to cancel its active draft or match immediately, including while a score or cancellation awaits confirmation. An optional ID such as `!cancel 12` must match that chat’s active match. A DM to the bot targets the server-chat match. The admin can be outside the roster. Confirmed results and Elo stay unchanged.
7. The organizer or either captain can use `!cancel 12` during picks. After teams lock, cancellation by a non-admin requires one captain to propose and the other to confirm. Dispute a pending score before proposing cancellation. Unfinished picks expire after 30 minutes of inactivity, locked matches and proposals after 24 hours. Expired and cancelled games have no effect on Elo.

One match can run per shared chat. Overlapping rosters for the same game cannot enter a second ranked match. Names ignore case and extra spaces. Different titles or abbreviations have separate ladders, so agree on a name before starting. Use up to 48 characters (96 UTF-8 bytes) without square brackets or pipes.

| Private reply | What it shows |
| --- | --- |
| `!elo Rocket League` | Your rating, rank and win/loss/draw record |
| `!leaderboard Rocket League` | Top ten players with their records |
| `!matches Rocket League` | Five most recent confirmed games, with dates in Toronto time |
| `!match 12` | Recorded teams, outcome, score if provided, Elo changes and resulting ratings |
| `!games` | Recently played titles with recorded results |

Everyone starts at 1,000 for each game. Expected score for A is `1 / (1 + 10 ** ((averageB - averageA) / 400))`. Each player on A gets `round(32 * (actual - expected))`, and B gets the opposite. Actual score is 1 for a win, 0.5 for a draw or 0 for a loss. Winning by a larger margin does not boost the change. Equal teams gain or lose 16 per player for a decisive result.

The bot stores active drafts, captain approvals, recorded names, identity keys, rosters, results and player ratings privately in `/var/lib/lounge-bot/matches.sqlite3`. Back it up with SQLite's backup API. Ratings follow TeamSpeak identities through nickname changes. Chat users can request match history and standings, but identity keys stay on the host. The bot checks expiry when handling ranked commands and adds no idle polling. Result storage, rating updates and active draft removal share one database transaction.

### View → Rankings

Anyone with the viewer URL can select a game and see the full Elo ladder, confirmed match history, team nicknames, captain roles and individual rating changes. Games appear after the first confirmed result. The most recently played game opens first. Dates use Toronto time, scores list A first and win percentage counts all matches including draws. Select any match for its rosters. Both tables support resizing and resetting columns.

The read-only exporter publishes `dist/rankings/index.json` at startup and when the bot closes the match database after a write. If a second write lands during export, a one-minute timer catches it by comparing the database modification time to the start of the last successful export. Unchanged databases skip the Python exporter. It uses a single SQLite snapshot and an atomic file replacement. No active drafts, identity keys, approval records or chat messages go into the file. The window rechecks the file every 15 seconds while open in a visible tab. It adds no ServerQuery connections.

For an existing installation, deploy the new viewer assets and `server/rankings.py` alongside `server/bot_elo.py`. Run these commands as root from `/opt/lounge-web`.

```sh
install -d -m 0755 dist/rankings
install -m 0644 server/lounge-rankings.path server/lounge-rankings.timer server/lounge-rankings.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now lounge-rankings.path lounge-rankings.timer lounge-rankings.service
```

The oneshot service exits after publishing. Check `systemctl is-active lounge-rankings.path lounge-rankings.timer` and `systemctl show -p Result lounge-rankings.service`. After restoring a backup, remove `/run/lounge-rankings/published` and run `systemctl start lounge-rankings.service` to force a rebuild. Keep the generated file out of source control.

### Client Stats → Rankings

Open Client Stats from a live connection or from Client List, including offline players. The Rankings tab starts on the player's most recently played game. Each game shows current Elo, rank, peak including the starting rating, wins, losses, draws and every confirmed match. A player with no confirmed games starts unranked at 1,000 Elo. The graph uses Toronto timestamps and plots the starting rating followed by the rating after each result. Click a point, use arrow keys or select a history row. **View match** opens that result in the server Rankings window with both rosters and individual rating changes. Scores always show Team A first.

The existing reader joins the current TeamSpeak identity to confirmed roster slots locally. The selected profile contains numeric match IDs, team and position, plus the total number of confirmed matches across all games. The viewer combines those slots with the public results and waits for the snapshots to agree. Nickname changes and duplicate display names do not affect the join. Archive-only profiles have no current matches until a returning identity is verified. Anyone with the viewer URL can see a player's confirmed history, including historical nicknames via match details. TeamSpeak identity keys and pending proposals remain private.

The reader caches the read-only lookup until SQLite file metadata changes. A database error leaves other client stats available. If match references exceed the reader's 4 MiB message budget, the reader temporarily omits those histories to protect the live feed. Deploy the reader and viewer files together, including `server/player_rankings.py`, and recycle the active viewer reader to load them. TeamSpeak and the bot keep running. Run `python3 -B -m unittest discover -s server` and `node --test tests/*.cjs` to verify the lookup, graph and client selection.
