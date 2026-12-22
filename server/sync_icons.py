"""Run locally on deployment or after changing channel or group artwork."""
from pathlib import Path
import roles
import roster

dest=roster.ICONS
dest.mkdir(exist_ok=True,mode=0o700)
roster.ICONS=Path('/var/lib/docker/volumes/teamspeak-data/_data/files/virtualserver_1/internal/icons')
roles.connect()
try:
    channels=roles.run('channellist -icon')
    for command in ('servergrouplist','channelgrouplist'):
        channels.extend(dict(channel_icon_id=g['iconid']) for g in roles.run(command)
                        if g.get('type')=='1' and g.get('iconid'))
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
print(len(saved),'unique room and group badges')
