---
description: Send a test push to your iPhone and show the kweenkl plugin's settings.
disable-model-invocation: true
---

Run: `python3 "${CLAUDE_PLUGIN_ROOT}/bin/kweenkl.py" test` then
`python3 "${CLAUDE_PLUGIN_ROOT}/bin/kweenkl.py" config`.

Report whether the test was sent and summarize the settings in plain words. Settings can be changed with
`python3 "${CLAUDE_PLUGIN_ROOT}/bin/kweenkl.py" config <key> <value>`:
- `min_seconds` — a finished turn is notified only if it took at least this long (default 60);
- `away_wait` — how long a permission question waits on the phone, in seconds (default 600, at most 840);
- `notify_stop`, `notify_waiting` — `true` or `false`.
If the user passed a setting and a value, apply it.

Arguments: $ARGUMENTS
