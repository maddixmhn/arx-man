"""What ARX Man can do on the computer. Looking is free; anything that changes something waits for a yes."""
import json, os, shutil, signal, subprocess
from pathlib import Path

LIMIT = 8000
SPEC = {
    "look_at_folder": ("List a folder.", {"path": "Folder path"}, False),
    "read_file": ("Read a text file.", {"path": "File path"}, False),
    "computer_status": ("Memory, processor, disk and graphics of this computer.", {}, False),
    "run_command": ("Run a shell command as the current user.", {"command": "The command", "why": "One short sentence for the user: what it does"}, True),
    "write_file": ("Write a text file. Replaces it if it exists.", {"path": "File path", "text": "Whole content", "why": "One short sentence for the user"}, True),
    "open_thing": ("Open an app, a file or a web address on the desktop.", {"target": "Address, path or app name"}, True),
}
TOOLS = [{"type": "function", "function": {"name": n, "description": d, "parameters": {"type": "object", "properties": {k: {"type": "string", "description": v} for k, v in p.items()}, "required": [k for k in p if k != "why"]}}} for n, (d, p, _) in SPEC.items()]
PRIVATE = (".ssh", ".gnupg", ".config/arx-man", ".aws", ".password-store", ".mozilla", ".config/chromium", ".netrc", ".git-credentials")


def _path(p):
    return Path(os.path.expanduser(p)).resolve()


def private(p):
    home, p = Path.home().resolve(), _path(p)
    return any(p == home / x or home / x in p.parents for x in PRIVATE) or p.name.startswith(".env")


def needs_yes(name, args):
    """Reading is free, except for places that hold keys and passwords."""
    return SPEC[name][2] or (name in ("read_file", "look_at_folder") and private(args.get("path", "")))


def _cut(t):
    return t if len(t) <= LIMIT else t[: LIMIT // 2] + f"\n… {len(t) - LIMIT} characters left out …\n" + t[-LIMIT // 2 :]


def do(name, args, machine):
    if name == "computer_status":
        return json.dumps(machine())
    if name == "look_at_folder":
        rows = sorted(_path(args["path"]).iterdir(), key=lambda f: (f.is_file(), f.name))
        return _cut("\n".join(f.name + ("/" if f.is_dir() else "") for f in rows) or "empty")
    if name == "read_file":
        with open(_path(args["path"]), errors="replace") as f:
            return _cut(f.read(400_000))
    if name == "write_file":
        p = _path(args["path"]); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(args["text"])
        return f"Wrote {len(args['text'])} characters to {p}"
    if name == "run_command":
        p = subprocess.Popen(["bash", "-c", args["command"]], cwd=Path.home(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
        try:
            out, _ = p.communicate(timeout=180)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL); out, _ = p.communicate()
            return _cut(out) + "\nStopped after 180 seconds."
        return f"{_cut(out)}\nexit code {p.returncode}"
    if name == "open_thing":
        t = args["target"]
        app = shutil.which(t) if "/" not in t and ":" not in t else None
        opener = shutil.which("xdg-open") or shutil.which("open")
        if not (app or opener):
            return "There is no desktop here."
        subprocess.Popen([app] if app else [opener, os.path.expanduser(t)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return "Opened"
    raise ValueError("Unknown tool")
