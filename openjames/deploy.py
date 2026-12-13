"""Install the listener as a background service that starts at login/boot and restarts on crash.

`openjames deploy` renders deploy/ for this machine, installs it (launchd on macOS, systemd --user on Linux),
starts it and verifies it is running. Safe to re-run (replaces the old service). `--print` only renders.
"""
from __future__ import annotations
import os, platform, shutil, subprocess, sys, time
from xml.sax.saxutils import escape
from .paths import ROOT, STATE

LABEL = "org.openjames.listener"


def service_path() -> str:
    """PATH for the service: launchd/systemd give jobs a bare PATH, so `claude`, `uv`, `codex`... would not be found."""
    dirs = [os.path.dirname(sys.executable), *(os.path.dirname(p) for n in ("claude", "codex", "gemini", "uv", "node") if (p := shutil.which(n))),
            os.path.expanduser("~/.local/bin"), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]
    return ":".join(dict.fromkeys(d for d in dirs if d))


def render(mac: bool, label: str = LABEL) -> "tuple[str, str]":
    """-> (file name, rendered text)."""
    src = ROOT / "deploy" / ("openjames.plist.tmpl" if mac else "openjames.service.tmpl")
    esc = escape if mac else str
    text = src.read_text()
    for k, v in {"LABEL": label, "ROOT": str(ROOT), "PYTHON": sys.executable, "PATH": service_path(), "HOME": os.path.expanduser("~")}.items():
        text = text.replace("{{" + k + "}}", esc(v))
    return (f"{label}.plist" if mac else "openjames.service"), text


def _sh(*cmd, **kw) -> "subprocess.CompletedProcess":
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def _err(r) -> str:
    return (r.stderr or r.stdout or f"exit {r.returncode}").strip().splitlines()[-1] if (r.stderr or r.stdout or r.returncode) else ""


def install_mac(text: str, name: str, label: str, say=print) -> dict:
    agents = os.path.expanduser("~/Library/LaunchAgents")
    os.makedirs(agents, exist_ok=True)                       # a fresh Mac may not have this folder yet
    target = os.path.join(agents, name)
    with open(target, "w") as f: f.write(text)
    os.chmod(target, 0o644)                                  # launchd refuses group/world-writable plists (I/O error 5)
    lint = _sh("plutil", "-lint", target)
    if lint.returncode: return dict(ok=False, why=f"plist invalid: {_err(lint)}")
    dom = f"gui/{os.getuid()}"
    _sh("launchctl", "bootout", f"{dom}/{label}")             # drop an older copy; "not loaded" is fine
    _sh("launchctl", "enable", f"{dom}/{label}")             # a previously disabled label would otherwise fail with error 5
    r = _sh("launchctl", "bootstrap", dom, target)
    if r.returncode:                                          # old launchctl / odd session: legacy verbs
        _sh("launchctl", "unload", target)
        r2 = _sh("launchctl", "load", "-w", target)
        if r2.returncode or "failed" in (r2.stderr + r2.stdout).lower():
            return dict(ok=False, why=f"launchctl bootstrap: {_err(r)}; load: {_err(r2)}", target=target)
    _sh("launchctl", "kickstart", "-k", f"{dom}/{label}")
    for _ in range(10):                                       # up to ~5 s for the process to appear
        p = _sh("launchctl", "print", f"{dom}/{label}")
        if p.returncode == 0 and "state = running" in p.stdout: return dict(ok=True, target=target, running=True)
        time.sleep(0.5)
    return dict(ok=p.returncode == 0, running=False, target=target, why="loaded but not running yet; see state/listener.err")


def install_linux(text: str, name: str, say=print) -> dict:
    d = os.path.expanduser("~/.config/systemd/user"); os.makedirs(d, exist_ok=True)
    target = os.path.join(d, name)
    with open(target, "w") as f: f.write(text)
    for cmd in (("daemon-reload",), ("enable", "--now", name), ("restart", name)):
        r = _sh("systemctl", "--user", *cmd)
        if r.returncode: return dict(ok=False, why=f"systemctl {cmd[0]}: {_err(r)}", target=target)
    _sh("loginctl", "enable-linger", os.environ.get("USER", ""))   # keep running after logout / start at boot
    return dict(ok=_sh("systemctl", "--user", "is-active", name).stdout.strip() == "active", target=target, running=True)


def install(say=print, label: str = LABEL) -> dict:
    """Render + install + start. Never raises: returns dict(ok, why?, target?, notes=[...])."""
    mac = platform.system() == "Darwin"
    STATE.mkdir(exist_ok=True)
    name, text = render(mac, label)
    try: r = install_mac(text, name, label, say) if mac else install_linux(text, name, say)
    except Exception as e: r = dict(ok=False, why=f"{type(e).__name__}: {e}")
    notes = []
    try:
        from .config import load
        if mac and "imessage" in load().channels:
            real = os.path.realpath(sys.executable)
            notes.append(f"iMessage needs Full Disk Access for the background job: System Settings > Privacy & Security > Full Disk Access > + > "
                         f"add {real} (press Cmd+Shift+G in the file dialog to type the path), then run `uv run openjames deploy` again.")
    except Exception: pass
    r["notes"] = notes
    return r


def main():
    if "--print" in sys.argv:
        name, text = render(platform.system() == "Darwin"); print(f"# {name}\n{text}"); return 0
    print("Installing the OpenJames background service ...")
    r = install()
    if r["ok"]:
        print(f"OK: OpenJames now runs in the background and starts by itself after every restart/login ({r['target']}).")
        print("Check any time: uv run openjames status      Logs: state/listener.err")
    else:
        print(f"FAILED: {r.get('why')}\nSend this message (and state/listener.err) to whoever helps you. Run in the foreground meanwhile: uv run openjames listen")
    for n in r["notes"]: print("NOTE:", n)
    return 0 if r["ok"] else 1


def status():
    mac = platform.system() == "Darwin"
    r = (_sh("launchctl", "print", f"gui/{os.getuid()}/{LABEL}") if mac else _sh("systemctl", "--user", "is-active", "openjames.service"))
    up = "state = running" in r.stdout if mac else r.stdout.strip() == "active"
    print("listener: " + ("running in the background" if up else "NOT running; run `uv run openjames deploy`"))
    err = STATE / "listener.err"
    if err.exists() and err.stat().st_size: print("last errors:\n" + "\n".join(err.read_text().splitlines()[-5:]))
    return 0 if up else 1
