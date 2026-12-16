# kweenkl for Claude Code

Walk away from a long Claude Code task. Your iPhone tells you when it's done, when Claude is waiting for you, and lets you approve its permission requests with a tap.

![Claude Code wants to delete a folder; the question arrives in the kweenkl app, Deny is tapped from the phone, nothing is deleted and Claude says why](https://raw.githubusercontent.com/antoinedelorme/kweenkl-claude-code/main/media/demo.gif)

<sub>A real Claude Code session; the kweenkl app runs in the iOS Simulator. [Watch with sound](https://kweenkl.com/claude-code/demo.mp4).</sub>

**Free, open source, two commands.** [kweenkl.com/claude-code](https://kweenkl.com/claude-code/)

- **Done**: a push when a turn that took more than a minute finishes, with Claude's last words.
- **Waiting**: a push when Claude needs your permission or your input.
- **Away mode**: `/kweenkl:away` sends permission requests to your phone. Tap *Allow*, *Allow for session* or *Deny*, or write a few words to tell Claude what to do instead. The usual prompt stays in the terminal too: answer wherever you are, the first answer wins. Nothing is ever approved without you.
- **Ask on phone**: when you're away, Claude can ask you a real question (2–6 choices) and wait for your tap.

### kweenkl or Remote Control?

Claude Code's own Remote Control lets the Claude app follow a session started with `--remote-control`, approve its prompts and push you when it needs you. If that's all you need, use it. kweenkl is for when Claude Code isn't the only thing running:

- **One app for everything**: Claude Code next to Codex or Gemini CLI, cron jobs, CI, n8n, Zapier, Make, and the Claude and ChatGPT apps. One channel per project, with history, search and charts.
- **Any session**: nothing to start differently; the plugin works in every session, and on a remote machine or in CI with one environment variable.
- **Questions from anything**: any script or agent can ask you a question with choices and wait for your tap, with one HTTP request.

Notifications go to a *decision channel* in the free [kweenkl](https://kweenkl.com) iPhone app. Nothing else leaves your machine: the plugin sends the project folder name, Claude's last message, and, in away mode, the command or file it asks to touch.

## Install

```
claude plugin marketplace add antoinedelorme/kweenkl-claude-code
claude plugin install kweenkl@kweenkl
```

Then, in Claude Code:

```
/kweenkl:setup
```

Install [kweenkl from the App Store](https://apps.apple.com/app/kweenkl/id6754047897). Claude shows a 4-character code. In the app, open **Settings → Connect AI Assistant** and type it. A decision channel named *Claude Code* is created and a test push arrives.

Already have a decision channel? `/kweenkl:setup channel <webhook URL>` uses it instead.

## Commands

| Command | What it does |
|---|---|
| `/kweenkl:setup` | Pair with the app and create the *Claude Code* channel |
| `/kweenkl:away` | Permission requests go to your phone |
| `/kweenkl:back` | Permission requests stay in the terminal |
| `/kweenkl:test` | Send a test push and show the settings |

## Settings

Stored in `~/.config/kweenkl/claude-code.json`. Change them with `/kweenkl:test min_seconds 120`, or with `python3 plugins/kweenkl/bin/kweenkl.py config <key> <value>`:

| Key | Default | Meaning |
|---|---|---|
| `min_seconds` | 60 | Only notify finished turns that took at least this long |
| `away_wait` | 600 | Seconds a permission question waits on the phone (840 at most) |
| `notify_stop` | true | Push when a long turn finishes |
| `notify_waiting` | true | Push when Claude waits for permission or input |

`KWEENKL_WEBHOOK_TOKEN` in the environment overrides the channel, which is handy on CI machines or remote boxes.

## Requirements

`python3` (standard library only) and the kweenkl app on an iPhone. The hooks never break a session: if kweenkl can't be reached, they say nothing.

## License

MIT
