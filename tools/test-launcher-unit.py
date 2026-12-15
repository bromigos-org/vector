#!/usr/bin/env python3
"""VECTOR's daemon as a user service (packaging/bromigos-vector/bromigos-vector.service), and
bin/bromigos-holo's use of it.

The unit:
  - is static (no [Install]: bromigOS starts it at login with `bromigos-holo start`), part of
    graphical-session.target and after it, so it ends with the session;
  - runs `bromigos-holo run` under the live session's display (`bromigos session exec`), only
    while a session runs (ExecCondition `bromigos-holo ready`);
  - comes back after a crash (Restart=on-failure) and gives up after a few (a start limit);
  - stops only the daemon (KillMode=process: his voice server outlives his restarts, as before);
  - passes `systemd-analyze --user verify`, when systemd-analyze is here (against a throwaway
    root holding stand-ins for the two programs it runs).

The launcher, with a stand-in systemctl that records its calls and starts the stand-in daemon
the way the unit would (`bromigos-holo run`, detached):
  - `start` starts the unit (after reset-failed) and says "started"; again, "already running"
    and nothing else; it never sends the daemon a command (no window);
  - a verb that needs him (`vector`) starts the unit too, then sends the verb;
  - `stop` stops the daemon through its socket and stops the unit too, so a daemon systemd was
    about to bring back stays down; with no daemon it still stops the unit, and says not running;
  - `restart now` stops, then starts the unit again;
  - `status` never starts him; not running, it says why when the unit knows (crashed and
    coming back, or gave up);
  - `run` with a daemon already answering starts nothing and exits 0 (no second daemon);
  - without a user manager here (no $XDG_RUNTIME_DIR/systemd/private), with BROMIGOS_NO_UNITS=1,
    from a checkout that isn't the package's tree, or when systemctl can't start the unit, it
    starts the daemon detached, as before;
  - `ready` passes with a session (`bromigos session` exits 0) and fails without one.

Nothing reaches a desktop or a real user manager: a throwaway HOME and runtime directory, no
display, stand-ins for systemctl, bromigos and the daemon (the fake brain environment's python,
as tools/test-launcher-verbs.py). Never `systemctl --user` on this machine.
Run: python3 tools/test-launcher-unit.py (the package's check() does).
"""
import configparser
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOLO = os.path.join(ROOT, "bin", "bromigos-holo")
UNIT = os.path.join(ROOT, "packaging", "bromigos-vector", "bromigos-vector.service")
fails = []

# the stand-in daemon (as test-launcher-verbs.py): python3 for the launcher's socket client;
# `-m holo.app` records its start, answers status, records every other command, quits on stop
DAEMON = r'''#!/usr/bin/python3
import os, socket, sys, time
if sys.argv[1:3] != ["-m", "holo.app"]:
    os.execv("/usr/bin/python3", ["/usr/bin/python3", *sys.argv[1:]])
run = os.environ["XDG_RUNTIME_DIR"]
with open(os.path.join(run, "started"), "a") as f:
    f.write(f"{time.time()}\n")
sock = os.path.join(run, "bromigos-holo.sock")
try:
    os.unlink(sock)
except FileNotFoundError:
    pass
s = socket.socket(socket.AF_UNIX)
s.bind(sock)
s.listen(8)
s.settimeout(0.2)
end = time.time() + 30
while time.time() < end:
    try:
        c, _ = s.accept()
    except socket.timeout:
        continue
    with c:
        cmd = c.recv(4096).decode()
        if cmd != "status":
            with open(os.path.join(run, "got"), "a") as f:
                f.write(cmd + "\n")
        c.sendall(b"{}" if cmd == "status" else b"ok")
    if cmd.startswith("stop"):
        break
s.close()
os.unlink(sock)
'''

# systemctl --user, standing in: every call recorded; the unit "loaded"; start runs the
# launcher's `run` detached, as the unit's ExecStart does; stop sends the daemon "stop now".
# $RUN/unit-state holds "ActiveState SubState" for show; $RUN/start-fails makes start fail.
SYSTEMCTL = r'''#!/bin/bash
RUN="$XDG_RUNTIME_DIR"
echo "$*" >> "$RUN/systemctl.log"
[ "$1" = --user ] || exit 9
shift
case "$1" in
    show)
        case "$3" in
            LoadState) echo loaded ;;
            ActiveState,SubState) tr ' ' '\n' < "$RUN/unit-state" 2>/dev/null || printf 'inactive\ndead\n' ;;
        esac ;;
    start)
        [ -e "$RUN/start-fails" ] && exit 1
        setsid -f "$HOLO_UNDER_TEST" run >/dev/null 2>&1 </dev/null ;;
    stop)
        /usr/bin/python3 - "$RUN/bromigos-holo.sock" <<'EOF'
import socket, sys
s = socket.socket(socket.AF_UNIX)
s.settimeout(2)
try:
    s.connect(sys.argv[1]); s.sendall(b"stop now"); s.recv(64)
except OSError:
    pass
EOF
        ;;
    reset-failed|import-environment) ;;
    *) exit 9 ;;
esac
'''

# bromigos, standing in: `bromigos session` exits as $RUN/session says (0 when it's missing)
BROMIGOS = r'''#!/bin/bash
[ "$1" = session ] || exit 9
exit "$(cat "$XDG_RUNTIME_DIR/session" 2>/dev/null || echo 0)"
'''


def check(ok, what):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        fails.append(what)


def write_exec(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o755)


class Box:
    """A throwaway HOME and runtime directory with the stand-ins; manager=True gives it a user
    manager's private socket, so the launcher uses the unit."""

    def __init__(self, manager=True):
        self.tmp = tempfile.TemporaryDirectory(prefix="vector-unit-test-")
        self.dir = self.tmp.name
        write_exec(os.path.join(self.dir, ".local/share/bromigos/venv-brain/bin/python"), DAEMON)
        write_exec(os.path.join(self.dir, "bin/systemctl"), SYSTEMCTL)
        write_exec(os.path.join(self.dir, "bin/bromigos"), BROMIGOS)
        self.srv = None
        if manager:
            os.makedirs(os.path.join(self.dir, "systemd"))
            self.srv = socket.socket(socket.AF_UNIX)
            self.srv.bind(os.path.join(self.dir, "systemd", "private"))

    def env(self, **extra):
        e = {"HOME": self.dir, "XDG_RUNTIME_DIR": self.dir, "XDG_STATE_HOME": os.path.join(self.dir, "state"),
             "PATH": os.path.join(self.dir, "bin") + ":/usr/bin:/bin", "LANG": "C.UTF-8",
             "HYPRLAND_INSTANCE_SIGNATURE": "none", "BROMIGOS_VECTOR_TREE": ROOT, "HOLO_UNDER_TEST": HOLO}
        e.update(extra)
        return e

    def holo(self, *args, timeout=60, **extra):
        return subprocess.run([HOLO, *args], env=self.env(**extra), capture_output=True, text=True, timeout=timeout)

    def lines(self, name):
        try:
            return open(os.path.join(self.dir, name)).read().splitlines()
        except FileNotFoundError:
            return []

    def calls(self):
        return [c.removeprefix("--user ") for c in self.lines("systemctl.log")]

    def clear(self, name):
        try:
            os.unlink(os.path.join(self.dir, name))
        except FileNotFoundError:
            pass

    def up(self):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(2)
        try:
            s.connect(os.path.join(self.dir, "bromigos-holo.sock"))
            s.sendall(b"status")
            return bool(s.recv(64))
        except OSError:
            return False
        finally:
            s.close()

    def close(self):
        if self.up():                                  # never outlives the test
            s = socket.socket(socket.AF_UNIX)
            s.settimeout(2)
            try:
                s.connect(os.path.join(self.dir, "bromigos-holo.sock"))
                s.sendall(b"stop now")
                s.recv(64)
            except OSError:
                pass
            finally:
                s.close()
            time.sleep(0.4)
        if self.srv:
            self.srv.close()
        self.tmp.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def gone(box, secs=5):
    end = time.time() + secs
    while time.time() < end:
        if not box.up():
            return True
        time.sleep(0.1)
    return False


def test_unit_file():
    cp = configparser.ConfigParser(interpolation=None, strict=True)
    cp.optionxform = str
    cp.read(UNIT)
    u, s = cp["Unit"], cp["Service"]
    check("Install" not in cp, "the unit is static (no [Install]): login starts it, nothing enables it")
    check(u.get("PartOf") == "graphical-session.target" and u.get("After") == "graphical-session.target",
          "it's part of graphical-session.target and after it (ends with the session)")
    check(s.get("ExecStart") == "/usr/bin/bromigos session exec /usr/lib/bromigos/vector/bin/bromigos-holo run",
          f"it runs `bromigos-holo run` under the live session's display ({s.get('ExecStart')})")
    check(s.get("ExecCondition") == "/usr/lib/bromigos/vector/bin/bromigos-holo ready",
          "it starts only while a Hyprland session runs (ExecCondition: bromigos-holo ready)")
    check(s.get("Restart") == "on-failure", "it comes back after a crash, never after a stop asked for (Restart=on-failure)")
    burst, interval = int(u.get("StartLimitBurst", "0")), int(u.get("StartLimitIntervalSec", "0"))
    check(0 < burst <= 10 and interval >= 60 and int(s.get("RestartSec", "0")) >= 1,
          f"no crash loop: a start limit ({burst} in {interval} s) and a pause between starts")
    check(s.get("KillMode") == "process", "only the daemon is the unit's to stop (his voice server outlives restarts)")
    pkg = open(os.path.join(ROOT, "packaging", "bromigos-vector", "PKGBUILD")).read()
    check('"$pkgdir/usr/lib/systemd/user/bromigos-vector.service"' in pkg,
          "the package installs it as /usr/lib/systemd/user/bromigos-vector.service")

    sa = shutil.which("systemd-analyze")
    if not sa:
        print("skip  systemd-analyze --user verify (systemd-analyze isn't installed here)")
        return
    with tempfile.TemporaryDirectory(prefix="vector-unit-verify-") as tmp:
        # the unit as installed, but running stand-ins for the two programs (verify checks
        # that each exists), so it verifies the same on a machine without bromigOS
        root = os.path.join(tmp, "root")
        text = open(UNIT).read()
        for prog in ("/usr/bin/bromigos", "/usr/lib/bromigos/vector/bin/bromigos-holo"):
            write_exec(root + prog, "#!/bin/sh\nexit 0\n")
            text = text.replace(prog + " ", root + prog + " ")
        unit = os.path.join(tmp, "units", "bromigos-vector.service")
        os.makedirs(os.path.dirname(unit))
        with open(unit, "w") as f:
            f.write(text)
        run = os.path.join(tmp, "run")
        os.makedirs(run, mode=0o700)
        env = {"HOME": tmp, "XDG_RUNTIME_DIR": run, "XDG_CONFIG_HOME": os.path.join(tmp, "config"),
               "XDG_STATE_HOME": os.path.join(tmp, "state"), "XDG_DATA_HOME": os.path.join(tmp, "data"),
               "XDG_CACHE_HOME": os.path.join(tmp, "cache"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
        r = subprocess.run([sa, "--user", "verify", unit], env=env, capture_output=True, text=True, timeout=60)
        out = (r.stdout + r.stderr).strip()
        check(text.count(root) == 3, "the verified copy runs the stand-ins (ExecCondition and ExecStart's two programs)")
        # verify exits 0 even for an unknown key: anything it says is a failure
        check(r.returncode == 0 and not out, f"systemd-analyze --user verify passes, silent (rc {r.returncode}: {out[-400:]!r})")


def test_start():
    with Box() as b:
        r = b.holo("start")
        calls = b.calls()
        check(r.returncode == 0 and r.stdout.strip() == "started",
              f"`start` with no daemon says started (rc {r.returncode}, {r.stdout.strip()!r}, {r.stderr.strip()!r})")
        check("reset-failed bromigos-vector.service" in calls and "start bromigos-vector.service" in calls
              and calls.index("reset-failed bromigos-vector.service") < calls.index("start bromigos-vector.service"),
              f"`start` starts the unit, after a reset-failed (a unit that gave up gets a fresh try) ({calls})")
        check(len(b.lines("started")) == 1 and b.up(), "one daemon started, by the unit (its `run`)")
        check(b.lines("got") == [], f"`start` sends the daemon no command, so no window opens (sent {b.lines('got')})")
        b.clear("systemctl.log")
        r = b.holo("start")
        check(r.returncode == 0 and r.stdout.strip() == "already running" and b.calls() == []
              and len(b.lines("started")) == 1,
              f"`start` again: already running, nothing started ({r.stdout.strip()!r}, {b.calls()})")
        r = b.holo("status")
        check(r.returncode == 0 and r.stdout.strip() == "{}", "`status` while running prints his state")

        b.clear("systemctl.log")
        r = b.holo("stop")
        check(r.returncode == 0 and r.stdout.strip() == "stopped" and gone(b),
              f"`stop` stops him ({r.stdout.strip()!r})")
        check(b.lines("got") == ["stop"], f"`stop` goes through his socket first (after his turn) (sent {b.lines('got')})")
        check("stop bromigos-vector.service" in b.calls(),
              f"`stop` stops the unit too, so systemd never brings him back ({b.calls()})")

        b.clear("systemctl.log")
        r = b.holo("stop")
        check(r.stdout.strip() == "not running" and "stop bromigos-vector.service" in b.calls(),
              f"`stop` with no daemon still stops the unit (one coming back after a crash stays down) ({b.calls()})")

        b.clear("systemctl.log")
        r = b.holo("status")
        check(r.stdout.strip() == "not running" and not any(c.startswith("start") for c in b.calls())
              and len(b.lines("started")) == 1,
              f"`status` never starts him, and stopped by you is a plain not running ({r.stdout.strip()!r})")
        with open(os.path.join(b.dir, "unit-state"), "w") as f:
            f.write("failed failed")
        r = b.holo("status")
        check(r.stdout.splitlines()[:1] == ["not running"] and "gave up" in r.stdout and "bromigos vector start" in r.stdout,
              f"`status` after he crashed and the unit gave up says so, and how to start him ({r.stdout!r})")
        with open(os.path.join(b.dir, "unit-state"), "w") as f:
            f.write("activating auto-restart")
        r = b.holo("status")
        check(r.stdout.splitlines()[:1] == ["not running"] and "after a crash" in r.stdout,
              f"`status` while the unit brings him back says so ({r.stdout!r})")
        b.clear("unit-state")

        b.clear("systemctl.log")
        r = b.holo("vector")
        check(r.returncode == 0 and "start bromigos-vector.service" in b.calls() and b.lines("got")[-1:] == ["vector"],
              f"a verb that needs him (`vector`) starts the unit, then sends it ({b.calls()}, {b.lines('got')[-1:]})")

        b.clear("systemctl.log")
        r = b.holo("restart", "now")
        calls = b.calls()
        check(r.returncode == 0 and r.stdout.strip() == "started" and len(b.lines("started")) == 3 and b.up(),
              f"`restart now` starts a new daemon ({r.stdout.strip()!r}, {len(b.lines('started'))} started in all)")
        check("stop bromigos-vector.service" in calls and "start bromigos-vector.service" in calls
              and calls.index("stop bromigos-vector.service") < calls.index("start bromigos-vector.service"),
              f"`restart now` stops the unit, then starts it ({calls})")

        r = b.holo("run", timeout=20)
        check(r.returncode == 0 and len(b.lines("started")) == 3,
              f"`run` with a daemon answering starts no second one and exits 0 (rc {r.returncode}, {r.stderr.strip()!r})")


def test_detached():
    cases = [
        ("no user manager in this runtime directory", {"manager": False}, {}),
        ("BROMIGOS_NO_UNITS=1", {}, {"BROMIGOS_NO_UNITS": "1"}),
        ("a launcher that isn't the package's tree", {}, {"BROMIGOS_VECTOR_TREE": "/usr/lib/bromigos/vector-elsewhere"}),
    ]
    for what, box, env in cases:
        with Box(**box) as b:
            r = b.holo("start", **env)
            check(r.returncode == 0 and r.stdout.strip() == "started" and len(b.lines("started")) == 1
                  and not any(c.startswith("start") for c in b.calls()),
                  f"{what}: `start` starts the daemon detached, as before ({r.stdout.strip()!r}, {b.calls()})")
            r = b.holo("stop", **env)
            check(r.stdout.strip() == "stopped" and not any(c.startswith("stop") for c in b.calls()),
                  f"{what}: `stop` needs no systemctl ({b.calls()})")
    with Box() as b:
        open(os.path.join(b.dir, "start-fails"), "w").close()
        r = b.holo("start")
        check(r.returncode == 0 and r.stdout.strip() == "started" and len(b.lines("started")) == 1
              and "didn't start" in r.stderr,
              f"the unit failing to start: the daemon is started directly, and it says why ({r.stderr.strip()!r})")


def test_ready():
    with Box() as b:
        r = b.holo("ready")
        check(r.returncode == 0, f"`ready` passes with a Hyprland session (rc {r.returncode})")
        with open(os.path.join(b.dir, "session"), "w") as f:
            f.write("1")
        env = b.env()
        env.pop("WAYLAND_DISPLAY", None)
        r = subprocess.run([HOLO, "ready"], env=env, capture_output=True, text=True, timeout=30)
        check(r.returncode == 1 and "no Hyprland session" in r.stderr,
              f"`ready` without a session fails at once: a restart after the session is skipped ({r.stderr.strip()!r})")
        r = b.holo("ready", WAYLAND_DISPLAY="wayland-gone")
        check(r.returncode == 1 and "is gone" in r.stderr, f"`ready` with the session's socket gone fails ({r.stderr.strip()!r})")


def main():
    test_unit_file()
    test_start()
    test_detached()
    test_ready()
    print(f"\n{len(fails)} failed" if fails else "\nall passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
