---
description: Away mode on — Claude Code's permission requests go to your iPhone, answered with a tap.
disable-model-invocation: true
---

Run: `python3 "${CLAUDE_PLUGIN_ROOT}/bin/kweenkl.py" away on`

Then tell the user, in two sentences: from now on, when Claude needs a permission, the question goes to
their iPhone (Allow / Allow for session / Deny, or a few words of instructions), while the usual prompt
stays in the terminal: the first answer wins, and nothing is approved without them. `/kweenkl:back` turns it off.

If the command says kweenkl is not set up, tell them to run `/kweenkl:setup` first.
