---
description: Connect Claude Code to the kweenkl app on your iPhone (pairing with a 4-character code).
disable-model-invocation: true
---

Connect this Claude Code to the user's kweenkl iPhone app. Follow these steps exactly.

1. Run: `python3 "${CLAUDE_PLUGIN_ROOT}/bin/kweenkl.py" setup start`
2. Show the user the 4-character code from the `CODE:` line, in large type, with the instruction printed under it
   (kweenkl → Settings → Connect AI Assistant → type the code → Connect). Also give the App Store link
   in case they don't have the app yet.
3. In the same turn, without waiting for the user to reply, run:
   `python3 "${CLAUDE_PLUGIN_ROOT}/bin/kweenkl.py" setup wait` (use a Bash timeout of 150000 ms).
   It waits until the code is typed in the app, creates a decision channel named "Claude Code" and
   sends a test notification.
4. Tell the user the result in one or two sentences. If it succeeded, add:
   - they will get a push when a turn longer than a minute finishes, or when Claude waits for them;
   - `/kweenkl:away` sends permission requests to the phone while they're away, `/kweenkl:back` brings them back.
   If the code expired, offer to start again.

If the user gave arguments, use them instead of pairing:
- a device token (from kweenkl → Settings → Copy Device Token):
  `python3 "${CLAUDE_PLUGIN_ROOT}/bin/kweenkl.py" setup token <TOKEN>`
- an existing decision channel's webhook URL or token:
  `python3 "${CLAUDE_PLUGIN_ROOT}/bin/kweenkl.py" setup channel <TOKEN_OR_URL>`

Never repeat a device token or webhook token back in your reply.

Arguments: $ARGUMENTS
