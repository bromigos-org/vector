# Nightly status fixtures

Status files of the nightly knowledge-base refresh (`bromigos-kb-sync`), in the shape
`tools/nightly_status.py` writes them, for `tools/test-nightly-status.py`. Times are fixed;
the test reads them at 2026-01-01 04:00 UTC (1767240000), an hour after the night's run started.

| File | Case |
|---|---|
| `bromigos-kb-sync-success.json` | Tonight's run wrote everything; it is the last success |
| `bromigos-kb-sync-partial.json` | Tonight's run finished but 3 writes did not land; last success is the night before |
| `bromigos-kb-sync-crash.json` | Tonight's run stopped on an error; last success is the night before |
| `bromigos-kb-sync-missed-window.json` | The latest run started two nights ago, past the 26-hour window |
| (no file) | Missing telemetry |
| `unenrolled-job.json` | A job not in `ENROLLED`, which must never be reported |
| `bromigos-kb-sync-with-text.json` | A status that also carries error and content text, which must never be reported |
