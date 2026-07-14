#!/usr/bin/env python3
"""Start agent.py --mode live as a fully detached background process."""
import os
import sys
import time

PID_FILE = "/tmp/live_bot.pid"
LOG_FILE = "live_screening.log"
WORKDIR = os.path.dirname(os.path.abspath(__file__))
PYTHON = os.path.join(WORKDIR, ".venv", "bin", "python")
SCRIPT = os.path.join(WORKDIR, "agent.py")

pid = os.fork()
if pid > 0:
    # Parent — wait for child then exit
    os.waitpid(pid, 0)
    if os.path.exists(PID_FILE):
        with open(PID_FILE) as f:
            print(f"✅ Live screening started (PID: {f.read().strip()})")
            print(f"📝 Log: {os.path.join(WORKDIR, LOG_FILE)}")
    sys.exit(0)

# First child — create new session
os.setsid()
os.chdir(WORKDIR)

pid2 = os.fork()
if pid2 > 0:
    # First child exits — orphan second child to init
    sys.exit(0)

# Second child — fully detached
sys.stdout.flush()
sys.stderr.flush()

devnull = os.open("/dev/null", os.O_RDONLY)
log = os.open(LOG_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)

os.dup2(devnull, 0)   # stdin
os.dup2(log, 1)        # stdout
os.dup2(log, 2)        # stderr

for fd in range(3, 1024):
    try:
        os.close(fd)
    except OSError:
        pass

# Write PID
with open(PID_FILE, "w") as f:
    f.write(str(os.getpid()))

os.execvp(PYTHON, [PYTHON, "-u", SCRIPT, "--mode", "live"])
