#!/usr/bin/env python3
"""kweenkl for Claude Code: push notifications and phone approvals.

One file, standard library only. Used by the plugin's hooks and commands:

  kweenkl.py hook <Event>            read a hook's JSON on stdin (UserPromptSubmit, Stop,
                                     Notification, PermissionRequest)
  kweenkl.py setup start             start pairing: prints a 4-character code
  kweenkl.py setup wait              wait for the code to be typed in the app, then
                                     create the "Claude Code" decision channel
  kweenkl.py setup token <TOKEN>     pair with a device token instead of a code
  kweenkl.py setup channel <TOKEN>   use an existing decision channel's webhook token
  kweenkl.py away on|off|status      route permission requests to the phone, or not
  kweenkl.py notify <message> [--title T] [--priority low|normal|high]
  kweenkl.py ask <message> --choices "A|B" [--detail D] [--wait SECONDS] [--text]
  kweenkl.py config [key value]      show or change a setting
  kweenkl.py test                    send a test notification

Settings live in ~/.config/kweenkl/claude-code.json (or $KWEENKL_CONFIG).
A hook never fails Claude Code: on any error it says nothing and exits 0.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

API = os.environ.get("KWEENKL_API", "https://api.kweenkl.com")
CONFIG_PATH = os.path.expanduser(
    os.environ.get("KWEENKL_CONFIG", "~/.config/kweenkl/claude-code.json"))
STATE_DIR = os.path.expanduser(
    os.environ.get("KWEENKL_STATE", "~/.cache/kweenkl-claude-code"))
USER_AGENT = "kweenkl-claude-code/0.1.0"

DEFAULTS = {
    "webhook_token": None,   # the decision channel this plugin writes to
    "channel_name": None,
    "away": False,           # permission requests go to the phone
    "min_seconds": 60,       # notify on Stop only after a turn this long
    "away_wait": 600,        # seconds a permission question waits for an answer
    "notify_stop": True,
    "notify_waiting": True,
}

ALLOW, ALLOW_SESSION, DENY = "Allow", "Allow for session", "Deny"


# ---------------------------------------------------------------- settings

def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH) as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    if os.environ.get("KWEENKL_WEBHOOK_TOKEN"):
        cfg["webhook_token"] = os.environ["KWEENKL_WEBHOOK_TOKEN"]
    return cfg


def save_config(cfg):
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    stored = {k: v for k, v in cfg.items() if k in DEFAULTS}
    tmp = CONFIG_PATH + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(stored, f, indent=2)
    os.replace(tmp, CONFIG_PATH)


def state_path(name):
    os.makedirs(STATE_DIR, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
    return os.path.join(STATE_DIR, safe)


# ---------------------------------------------------------------- HTTP

def http(method, url, body=None, headers=None, timeout=15):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("User-Agent", USER_AGENT)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode() or "{}"
            return r.status, json.loads(raw)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except ValueError:
            return e.code, {}


def mcp_call(tool, arguments, timeout=20):
    """Call a tool of the open MCP endpoint and return its text."""
    status, res = http("POST", API + "/mcp", {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": tool, "arguments": arguments},
    }, {"Accept": "application/json, text/event-stream"}, timeout)
    if status != 200 or "result" not in res:
        raise RuntimeError(f"kweenkl MCP {tool} failed ({status}): {res.get('error', res)}")
    return "\n".join(c.get("text", "") for c in res["result"].get("content", []))


def clip(text, n):
    text = (text or "").strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def send(cfg, message, title=None, priority="normal", ask=None, timeout=10):
    token = cfg.get("webhook_token")
    if not token:
        raise RuntimeError("kweenkl is not set up: run /kweenkl:setup")
    body = {"message": clip(message, 1000) or "(empty)", "priority": priority}
    if title:
        body["title"] = clip(title, 100)
    if ask:
        body["ask"] = ask
    status, res = http("POST", f"{API}/webhook/{token}", body, timeout=timeout)
    if status >= 300:
        err = res.get("error", res)
        if isinstance(err, dict):
            err = err.get("code", "") + ": " + err.get("message", "")
        raise RuntimeError(f"kweenkl refused the notification ({status}): {err}")
    return res


def wait_answer(answer_url, seconds):
    """Poll a question until answered, expired, cancelled, or `seconds` pass."""
    deadline = time.time() + seconds
    state = {"status": "pending"}
    while time.time() < deadline:
        wait = int(max(1, min(25, deadline - time.time())))
        try:
            status, state = http("GET", f"{answer_url}?wait={wait}", timeout=wait + 10)
        except (OSError, ValueError):
            time.sleep(3)
            continue
        if status == 404:
            return {"status": "cancelled"}
        state = state.get("question", state)
        if state.get("status") != "pending":
            return state
    return state


def cancel(answer_url):
    try:
        http("DELETE", answer_url, timeout=10)
    except OSError:
        pass


# ---------------------------------------------------------------- hook helpers

def project_name(event):
    cwd = event.get("cwd") or os.getcwd()
    return os.path.basename(cwd.rstrip("/")) or cwd


def last_assistant_text(event):
    text = event.get("last_assistant_message")
    if isinstance(text, str) and text.strip():
        return text
    path = event.get("transcript_path")
    if not path:
        return ""
    try:
        with open(os.path.expanduser(path), "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 400_000))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return ""
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if entry.get("type") != "assistant":
            continue
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, str) and content.strip():
            return content
        if isinstance(content, list):
            parts = [c.get("text", "") for c in content
                     if isinstance(c, dict) and c.get("type") == "text"]
            joined = "\n".join(p for p in parts if p.strip())
            if joined.strip():
                return joined
    return ""


def turn_seconds(event):
    try:
        with open(state_path(event.get("session_id", "default") + ".start")) as f:
            return time.time() - float(f.read().strip())
    except (OSError, ValueError):
        return None


def describe_tool(name, tool_input):
    """A one-line summary and a longer detail for a permission request."""
    ti = tool_input if isinstance(tool_input, dict) else {}
    if name == "Bash":
        cmd = ti.get("command", "")
        desc = ti.get("description")
        summary = f"{desc}\n$ {clip(cmd, 160)}" if desc else f"$ {clip(cmd, 200)}"
        return summary, cmd
    if name in ("Edit", "Write", "MultiEdit", "NotebookEdit", "Read"):
        path = ti.get("file_path") or ti.get("notebook_path") or ""
        detail = ti.get("new_string") or ti.get("content") or ""
        return f"{name} {path}", detail
    if name == "WebFetch":
        return f"Fetch {ti.get('url', '')}", ti.get("prompt", "")
    summary = json.dumps(ti, ensure_ascii=False)
    return clip(f"{name} {summary}", 200), json.dumps(ti, ensure_ascii=False, indent=2)


def emit(obj):
    sys.stdout.write(json.dumps(obj))
    sys.stdout.flush()


# ---------------------------------------------------------------- hooks

def hook_user_prompt_submit(event, cfg):
    with open(state_path(event.get("session_id", "default") + ".start"), "w") as f:
        f.write(str(time.time()))


def hook_stop(event, cfg):
    if not cfg.get("notify_stop") or event.get("stop_hook_active"):
        return
    elapsed = turn_seconds(event)
    if elapsed is None or elapsed < float(cfg.get("min_seconds", 60)):
        return
    minutes = int(elapsed // 60)
    took = f"{minutes} min" if minutes else f"{int(elapsed)} s"
    text = last_assistant_text(event) or "Claude has finished."
    send(cfg, clip(text, 600), title=f"✅ {project_name(event)} · done in {took}")


def hook_notification(event, cfg):
    if not cfg.get("notify_waiting"):
        return
    kind = event.get("notification_type", "")
    if kind not in ("", "permission_prompt", "idle_prompt", "elicitation_dialog"):
        return
    if kind == "permission_prompt":
        if cfg.get("away"):
            return  # the PermissionRequest hook already asked on the phone
        # Only when the turn has run long enough that nobody is probably watching.
        elapsed = turn_seconds(event)
        if elapsed is not None and elapsed < float(cfg.get("min_seconds", 60)):
            return
    message = event.get("message") or "Claude is waiting for you."
    send(cfg, message, title=f"⏳ {project_name(event)} · waiting for you",
         priority="high" if kind == "permission_prompt" else "normal")


def hook_permission_request(event, cfg):
    if not cfg.get("away"):
        return  # at the keyboard: the usual dialog
    name = event.get("tool_name", "a tool")
    summary, detail = describe_tool(name, event.get("tool_input"))
    wait = min(int(cfg.get("away_wait", 600)), 840)  # the hook's timeout is 900 s
    ask = {
        "choices": [ALLOW, ALLOW_SESSION, DENY],
        "recommended": ALLOW,
        "allow_text": True,
        "expires_in": max(60, wait),
        "remind": False,
    }
    if detail and detail.strip():
        ask["detail"] = clip(detail, 2000)
    res = send(cfg, f"{summary}\n\nAnswer here, or write what to do instead.",
               title=f"🔐 {project_name(event)} · {name}", priority="high", ask=ask)
    url = (res.get("question") or {}).get("answer_url")
    if not url:
        return
    state = wait_answer(url, wait)
    if state.get("status") != "answered":
        cancel(url)
        return  # no answer: fall back to the dialog in the terminal
    choice = (state.get("answer") or [None])[0]
    words = (state.get("text") or "").strip()
    if choice in (ALLOW, ALLOW_SESSION):
        decision = {"behavior": "allow"}
        suggestions = event.get("permission_suggestions")
        if choice == ALLOW_SESSION and suggestions:
            decision["updatedPermissions"] = suggestions
    else:
        reason = "The user denied this from their phone."
        if words:
            reason += f" They said: {words}"
        decision = {"behavior": "deny", "message": reason}
    emit({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": decision}})


HOOKS = {
    "UserPromptSubmit": hook_user_prompt_submit,
    "Stop": hook_stop,
    "Notification": hook_notification,
    "PermissionRequest": hook_permission_request,
}


def detach():
    """Return in the parent at once (Claude Code goes on); the child carries on alone."""
    if not hasattr(os, "fork"):
        return False
    if os.fork() > 0:
        return True
    os.setsid()
    if os.fork() > 0:
        os._exit(0)
    devnull = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(devnull, fd)
    return False


def sweep_state(days=7):
    cutoff = time.time() - days * 86400
    try:
        for name in os.listdir(STATE_DIR):
            path = os.path.join(STATE_DIR, name)
            if name.endswith(".start") and os.path.getmtime(path) < cutoff:
                os.remove(path)
    except OSError:
        pass


def run_hook(name):
    try:
        event = json.loads(sys.stdin.read() or "{}")
        cfg = load_config()
        if name != "UserPromptSubmit" and not cfg.get("webhook_token"):
            return 0
        if name == "UserPromptSubmit":
            sweep_state()
        if name in ("Stop", "Notification") and not os.environ.get("KWEENKL_DEBUG"):
            if detach():
                return 0
            try:
                HOOKS[name](event, cfg)
            finally:
                os._exit(0)
        HOOKS[name](event, cfg)
    except Exception as e:  # a notification must never break a session
        if os.environ.get("KWEENKL_DEBUG"):
            print(f"kweenkl hook {name}: {e}", file=sys.stderr)
    return 0


# ---------------------------------------------------------------- setup

def create_channel(device_token, cfg):
    status, res = http("POST", API + "/api/v1/channels", {
        "name": "Claude Code",
        "description": "Claude Code: finished turns, waiting sessions, permission requests.",
        "kind": "decision",
        "icon": "🤖",
    }, {"Authorization": "Bearer " + device_token})
    if status >= 300:
        raise RuntimeError(f"could not create the channel ({status}): {res.get('error', res)}")
    channel = res.get("channel", res)
    token = channel.get("webhook_token")
    if not token:
        url = channel.get("webhook_url") or res.get("webhook_url", "")
        token = url.rstrip("/").rsplit("/", 1)[-1] if url else None
    if not token:
        raise RuntimeError(f"the channel was created but no webhook token came back: {res}")
    cfg["webhook_token"] = token
    cfg["channel_name"] = channel.get("name", "Claude Code")
    save_config(cfg)
    send(cfg, "Claude Code will tell you here when a long task is done, when it waits for "
              "you, and, in away mode, ask your permission.", title="✅ kweenkl is connected")
    print(f"Connected. Notifications go to the decision channel \"{cfg['channel_name']}\" "
          "(a test notification was just sent).")


def setup(args):
    cfg = load_config()
    sub = args[0] if args else "start"
    pending = state_path("pairing.json")
    if sub == "start":
        text = mcp_call("kweenkl_login", {"has_app": True})
        code = re.search(r"Enter this code: \*\*([A-Z0-9]{4})\*\*", text)
        session = re.search(r'session_id: "([0-9a-f-]{36})"', text)
        if not code or not session:
            raise RuntimeError("unexpected answer from kweenkl:\n" + text)
        with open(pending, "w") as f:
            json.dump({"session_id": session.group(1), "code": code.group(1),
                       "started": time.time()}, f)
        print(f"CODE: {code.group(1)}")
        print("On your iPhone: kweenkl → Settings → Connect AI Assistant → type the code → "
              "Connect. It expires in 2 minutes.")
        print("No app yet? https://apps.apple.com/app/kweenkl/id6754047897")
        return 0
    if sub == "wait":
        try:
            with open(pending) as f:
                p = json.load(f)
        except (OSError, ValueError):
            raise RuntimeError("no pairing in progress: run `setup start` first")
        deadline = p["started"] + 125
        while time.time() < deadline:
            text = mcp_call("kweenkl_login_check", {"session_id": p["session_id"]})
            token = re.search(r"Device Token\*\*[^\n]*\n`([^`]+)`", text)
            if token:
                os.remove(pending)
                create_channel(token.group(1), cfg)
                return 0
            if "expired" in text.lower() or "not found" in text.lower():
                break
            time.sleep(3)
        print("The code expired before it was typed. Run /kweenkl:setup again.")
        return 1
    if sub == "token" and len(args) > 1:
        create_channel(args[1].strip(), cfg)
        return 0
    if sub == "channel" and len(args) > 1:
        cfg["webhook_token"] = args[1].strip().rstrip("/").rsplit("/", 1)[-1]
        cfg["channel_name"] = None
        save_config(cfg)
        send(cfg, "Claude Code is connected to this channel.", title="✅ kweenkl is connected")
        print("Connected; a test notification was sent.")
        return 0
    print(__doc__)
    return 2


# ---------------------------------------------------------------- CLI

def opt(args, name, default=None):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            value = args[i + 1]
            del args[i:i + 2]
            return value
    return default


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, args = argv[0], list(argv[1:])
    if cmd == "hook":
        return run_hook(args[0]) if args and args[0] in HOOKS else 0
    try:
        if cmd == "setup":
            return setup(args)
        cfg = load_config()
        if cmd == "away":
            if args and args[0] in ("on", "off"):
                cfg["away"] = args[0] == "on"
                save_config(cfg)
            state = "ON: permission requests go to your phone" if cfg["away"] else \
                    "OFF: permission requests stay in the terminal"
            print(f"Away mode {state}.")
            return 0
        if cmd == "config":
            if len(args) == 2 and args[0] in DEFAULTS and args[0] != "webhook_token":
                value = args[1]
                if value.lower() in ("true", "false"):
                    value = value.lower() == "true"
                elif re.fullmatch(r"\d+", value):
                    value = int(value)
                cfg[args[0]] = value
                save_config(cfg)
            shown = dict(cfg)
            if shown.get("webhook_token"):
                shown["webhook_token"] = shown["webhook_token"][:8] + "…"
            print(json.dumps(shown, indent=2, ensure_ascii=False))
            return 0
        if cmd == "notify":
            title = opt(args, "--title")
            priority = opt(args, "--priority", "normal")
            send(cfg, " ".join(args), title=title, priority=priority)
            print("Sent.")
            return 0
        if cmd == "ask":
            choices = opt(args, "--choices", "Yes|No")
            detail = opt(args, "--detail")
            wait = int(opt(args, "--wait", "300"))
            allow_text = "--text" in args
            if allow_text:
                args.remove("--text")
            ask = {"choices": [c.strip() for c in choices.split("|") if c.strip()],
                   "expires_in": max(60, wait), "allow_text": allow_text}
            if detail:
                ask["detail"] = clip(detail, 2000)
            res = send(cfg, " ".join(args), title="❓ Claude asks", priority="high", ask=ask)
            url = (res.get("question") or {}).get("answer_url")
            state = wait_answer(url, wait) if url else {"status": "error"}
            if state.get("status") == "pending" and url:
                cancel(url)
                state = {"status": "unanswered"}
            print(json.dumps({k: state.get(k) for k in ("status", "answer", "text")},
                             ensure_ascii=False))
            return 0
        if cmd == "test":
            send(cfg, "If you read this on your phone, the plugin works.",
                 title="🔔 kweenkl test from Claude Code")
            print("Test notification sent.")
            return 0
    except RuntimeError as e:
        print(f"kweenkl: {e}", file=sys.stderr)
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
