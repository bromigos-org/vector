#!/usr/bin/env python3
"""A daemon reply timeout must fail stop and restart without claiming success."""
import os
from pathlib import Path
import socket
import subprocess
import tempfile
from threading import Thread

HOLO = Path(__file__).resolve().parents[1] / "bin" / "bromigos-holo"


def main():
    with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as server:
        server.bind(os.path.join(tmp, "bromigos-holo.sock"))
        server.listen()
        server.settimeout(2)
        env = {"HOME": tmp, "XDG_RUNTIME_DIR": tmp, "PATH": "/usr/bin:/bin",
               "XDG_STATE_HOME": os.path.join(tmp, "state"), "BROMIGOS_NO_UNITS": "1"}
        for verb in ("stop", "restart"):
            launcher = subprocess.Popen([HOLO, verb, "now"], env=env,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

            def reply():
                connection, _ = server.accept()
                with connection:
                    command = connection.recv(4096)
                    # holo/app.py's _serve emits "timeout" when the GTK callback
                    # does not complete. command() rejects unknown verbs.
                    connection.sendall(b"timeout" if command == b"stop now" else b"unknown command")

            worker = Thread(target=reply)
            worker.start()
            try:
                stdout, stderr = launcher.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                launcher.kill()
                launcher.communicate()
                raise AssertionError(f"{verb} kept waiting after the daemon replied timeout")
            finally:
                worker.join()
            assert launcher.returncode == 1 and not stdout and "timeout" in stderr, (
                verb, launcher.returncode, stdout, stderr)
    print("all passed")


if __name__ == "__main__":
    main()
