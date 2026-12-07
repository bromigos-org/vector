#!/usr/bin/env python3
"""bromigos-vector carries its restart.d drop-in, so `bromigos update` restarts VECTOR's user
services after an upgrade (packaging/bromigos-vector/restart.toml).

Runs the PKGBUILD's package() into a temp pkgdir and checks the installed file by the rules
bromigOS's reader applies (core/crates/bromigos-core/src/restartd.rs): only `package`, `unit`
and `app` at the top, only `name` and `policy` in a unit, a real unit name, a known policy. It
also checks that each unit's program is in the package, so a renamed module is noticed."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PKG = os.path.join(REPO, "packaging", "bromigos-vector")
BAD = [0]


def ok(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else f"  {detail}"))
    if not cond:
        BAD[0] += 1


def valid_unit(name):
    """restartd.rs valid_unit: A-Za-z0-9:_.-@, at most 255, no leading '-', a known type."""
    return (len(name) <= 255 and not name.startswith("-")
            and any(name.endswith(t) and len(name) > len(t) for t in (".service", ".socket", ".timer"))
            and re.fullmatch(r"[A-Za-z0-9:_.\\@-]+", name) is not None)


TMP = tempfile.mkdtemp(prefix="vector-restartd-test-")
try:
    pkgdir = os.path.join(TMP, "pkg")
    shims = os.path.join(TMP, "bin")
    os.makedirs(shims)
    os.symlink(sys.executable, os.path.join(shims, "python"))       # package() byte-compiles with `python`
    run = subprocess.run(["bash", "-ec", 'startdir="$PWD"; source ./PKGBUILD; pkgdir="$1"; package', "package", pkgdir],
                         cwd=PKG, env=dict(os.environ, PATH=shims + os.pathsep + os.environ["PATH"]),
                         capture_output=True, text=True, timeout=600)
    ok(run.returncode == 0, "package() runs", run.stderr[-800:])

    path = os.path.join(pkgdir, "usr/share/bromigos/restart.d/bromigos-vector.toml")
    ok(os.path.isfile(path), "the package carries /usr/share/bromigos/restart.d/bromigos-vector.toml")
    ok(oct(os.stat(path).st_mode & 0o777) == "0o644" if os.path.isfile(path) else False, "it's 0644")
    doc = tomllib.load(open(path, "rb")) if os.path.isfile(path) else {}
    ok(set(doc) <= {"package", "unit", "app"}, "only package, unit and app at the top", set(doc))
    ok(doc.get("package") == "bromigos-vector", "it names its package", doc.get("package"))
    units = doc.get("unit", [])
    names = [u.get("name") for u in units]
    ok(names == ["bromigos-vector-mcp.service", "bromigos-vector-exporter.service"],
       "it restarts the LAN tool server and the exporter, in that order", names)
    for u in units:
        ok(set(u) <= {"name", "policy"}, f"{u.get('name')}: only name and policy", set(u))
        ok(valid_unit(u.get("name", "")), f"{u.get('name')}: a unit name bromigOS accepts")
        ok(u.get("policy", "restart") in ("restart", "notify"), f"{u.get('name')}: a known policy", u.get("policy"))
    ok(not doc.get("app"), "no app entries: VECTOR himself is bromigOS's own piece")

    lib = os.path.join(pkgdir, "usr/lib/bromigos/vector")
    for program in ("holo/vector/mcp_lan.py", "tools/vector-exporter.py"):
        ok(os.path.isfile(os.path.join(lib, program)), f"the package has what the units run: {program}")
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("all passed" if not BAD[0] else f"{BAD[0]} failed")
sys.exit(1 if BAD[0] else 0)
