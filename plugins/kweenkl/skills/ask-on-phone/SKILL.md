---
description: Ask the user a question on their iPhone and wait for the tapped answer. Use when the user said they are away, asked to be asked on their phone, or kweenkl away mode is on, and you need a decision you cannot make from the task.
---

The user can answer a question from their iPhone with the kweenkl app. Use it when:
- the user said they are stepping away, or asked you to ask them on their phone, or away mode is on
  (`python3 "${CLAUDE_PLUGIN_ROOT}/bin/kweenkl.py" away status` says ON); and
- you need a decision that is theirs: something that can't be undone, or two reasonable options.

Don't ask what you can decide from the task, and don't ask the same thing twice.

Run (Bash timeout a little above the wait, in milliseconds):

```
python3 "${CLAUDE_PLUGIN_ROOT}/bin/kweenkl.py" ask "<the question, saying what each choice makes you do>" \
  --choices "<Choice 1>|<Choice 2>" [--detail "<command, diff or list to read before deciding>"] \
  [--text] [--wait 300]
```

- 2 to 6 choices, 40 characters at most each. `--text` lets the user write a few words instead.
- The output is JSON: `status` is `answered` (then `answer` is the list of choices, `text` their words),
  or `unanswered` / `expired`. Without an answer, don't assume one: do what is safe, or stop and say
  what you're waiting for.
