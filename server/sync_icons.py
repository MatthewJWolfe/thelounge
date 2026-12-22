"""Run locally on deployment or after changing channel artwork."""
from pathlib import Path
import roles
import roster

dest=roster.ICONS
dest.mkdir(exist_ok=True,mode=0o700)
roster.ICONS=Path('/var/lib/docker/volumes/teamspeak-data/_data/files/virtualserver_1/internal/icons')
roles.connect()
try:
    channels=roles.run('channellist -icon')
finally:
    roles.ssh.close()
import base64
saved=set()
for room in channels:
    png=roster.icon(room)
    if png:
        path=dest / ('icon_'+str(int(room['channel_icon_id']) & 0xffffffff))
        path.write_bytes(base64.b64decode(png))
        saved.add(path)
print(len(saved),'unique room badges')
