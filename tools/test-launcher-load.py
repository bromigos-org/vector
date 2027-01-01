#!/usr/bin/env python3
"""tools/test-launcher-verbs.py, unchanged, on a busy machine: N busy loops (by default one for
each CPU this process may run on) for as long as that test runs.

On an idle machine the launcher's timings are far inside their bounds; with every CPU busy,
each new interpreter costs some hundreds of milliseconds. The launcher used to start one for
every status it asked while it waited (every 0.25 s for a stop, every 0.1 s for a start), and
`stop now` went past its 1.5 s bound under load (vector#113, vector#122). This runs the same
test, with the same bounds, under that load.

A shared machine can show more CPUs than it really has: give N then, more than the real
count to reproduce the old failure. On one that showed 32 CPUs and had about 10, 24 loops
failed the old launcher's `stop now` in 3 runs of 4 (1.9-2.5 s) and passed the new one's in
4 of 4 (0.3-0.9 s).

Run: python3 tools/test-launcher-load.py [N]
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERBS = os.path.join(ROOT, "tools", "test-launcher-verbs.py")


def main():
    if len(sys.argv) > 1:
        n = int(sys.argv[1])
    elif hasattr(os, "sched_getaffinity"):
        n = len(os.sched_getaffinity(0))
    else:
        n = os.cpu_count() or 1
    busy = [subprocess.Popen([sys.executable, "-I", "-S", "-c", "while True: pass"]) for _ in range(n)]
    try:
        print(f"with {n} busy loop(s):", flush=True)
        r = subprocess.run([sys.executable, VERBS], timeout=600)
    finally:
        for p in busy:
            p.kill()
        for p in busy:
            p.wait()
    print("\nall passed" if r.returncode == 0 else "\nthe launcher test failed under load")
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
