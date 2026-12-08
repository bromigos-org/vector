#!/usr/bin/env python3
"""Check that the real work limits command lists both memory-version paths.

    python3 tools/test-limits-memory-versions.py

Offline, with an empty private overlay. The limits command does not need any
values from bromigos-core, but holo/private.py imports its module on startup.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {"holo/vector/memory_versions.py", "tools/test-memory-versions.py"}

with tempfile.TemporaryDirectory(prefix="vector-limits-test-") as home:
    config = Path(home) / ".config"
    lib = config / "bromigos" / "lib"
    lib.mkdir(parents=True)
    (lib / "bromigos_private.py").touch()
    env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=str(config))
    result = subprocess.run(
        [str(ROOT / "bin/bromigos-holo"), "work", "limits", "vector"],
        env=env,
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )

limits = json.loads(result.stdout)["bromigos-org/vector"]
missing = EXPECTED.difference(limits)
if missing:
    raise SystemExit("Missing work limits: " + ", ".join(sorted(missing)))
print("Both memory-version paths are protected")
