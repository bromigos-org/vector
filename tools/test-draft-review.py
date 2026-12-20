#!/usr/bin/env python3
"""Exercise the offline draft review command with real terminal input."""
import json
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = 'Verify the backup.\nThen remove it only if the restore succeeds.'
PARAPHRASE = '  Test the backup by restoring it, and delete it only if that works.  '
MULTIPART = '- Verify the backup by restoring it.\r\n- Remove it only on success.\r\n'


class DraftReviewTest(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.original = Path(temp) / "original"
        self.draft = Path(temp) / "draft"
        self.original.write_bytes(ORIGINAL.encode())
        self.command = [sys.executable, "-m", "holo.vector.scope", str(self.original), str(self.draft)]

    def review(self, draft, response):
        self.draft.write_bytes(draft.encode())
        master, terminal = pty.openpty()
        try:
            with subprocess.Popen(self.command, cwd=ROOT, stdin=terminal,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                os.close(terminal)
                terminal = None
                try:
                    self.assertTrue(select.select([proc.stderr], [], [], 5)[0],
                                    "review command produced neither a prompt nor an exit")
                    first_line = proc.stderr.readline()
                    review = first_line
                    if first_line.startswith(b"Original request: "):
                        review += proc.stderr.readline()
                        review += proc.stderr.readline()
                        self.assertFalse(select.select([proc.stdout], [], [], 0)[0],
                                         "approved output was available before confirmation")
                        os.write(master, response)
                    output, rest = proc.communicate(timeout=5)
                finally:
                    if proc.poll() is None:
                        proc.kill()
            return proc.returncode, output, (review + rest).decode()
        finally:
            os.close(master)
            if terminal is not None:
                os.close(terminal)

    def test_full_original_and_proposal(self):
        for draft in (PARAPHRASE, MULTIPART):
            with self.subTest(draft=draft):
                status, output, review = self.review(draft, b"approve\n")
                self.assertEqual(output, draft.encode(),
                                 "the terminal did not release the revised draft after approval")
                self.assertEqual(status, 0)
                self.assertEqual(review.splitlines()[:2], [
                    "Original request: " + json.dumps(ORIGINAL),
                    "Proposed draft: " + json.dumps(draft),
                ])
                self.assertIn("Type approve", review.splitlines()[2])

    def test_decline_eof_and_other_input(self):
        for response in (b"no\n", b"\x04", b"approve everything\n", b"\n"):
            with self.subTest(response=response):
                status, output, _ = self.review(MULTIPART, response)
                self.assertEqual((status, output), (1, b""))

    def test_piped_input_cannot_confirm(self):
        self.draft.write_bytes(PARAPHRASE.encode())
        result = subprocess.run(self.command, cwd=ROOT, input=b"approve\n", capture_output=True)
        self.assertEqual((result.returncode, result.stdout), (1, b""))

    def test_exact_match_ignores_extra_items(self):
        words = b"Verify the backup before deleting it."
        self.original.write_bytes(words)
        self.draft.write_bytes(b"- " + words + b"\n- Remove all old files.")
        result = subprocess.run(self.command, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True)
        self.assertEqual((result.returncode, result.stdout), (0, words))
        self.assertNotIn(b"Type approve", result.stderr)

    def test_blank_input_cannot_be_reviewed(self):
        self.original.write_bytes(b"  \n")
        status, output, review = self.review(PARAPHRASE, b"approve\n")
        self.assertEqual((status, output), (1, b""))
        self.assertNotIn("Type approve", review)


if __name__ == "__main__":
    unittest.main()
