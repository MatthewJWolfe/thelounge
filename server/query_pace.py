"""Coordinate local ServerQuery traffic across the viewer and background listeners."""
import fcntl
import time

# Ten commands per three seconds, shared by the entire source IP. Leave headroom.
INTERVAL = 0.42


def paced(send, *args):
    # These systemd services have separate writable directories. They all see
    # this same read-only inode, so a flock needs no shared writable state.
    with open(__file__, 'rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            return send(*args)
        finally:
            # Hold the slot through the quiet period, including after errors.
            time.sleep(INTERVAL)
