"""Run the optional Gmail signup in a detached background process after the wizard finished.

The SMS code is requested and received over the user's first chat channel: the prompt goes out via
outbox/, the listener hands a bare 6-digit reply to state/gmail_code instead of treating it as a task.
The job file holds the phone number, so it is mode 600 and deleted as soon as the worker has read it.
"""
from __future__ import annotations
import json, os, re, subprocess, sys, time
from .paths import ROOT, STATE, OUTBOX

JOB, WAIT, CODE, LOG = STATE / "gmail_job.json", STATE / "gmail_wait", STATE / "gmail_code", STATE / "gmail.log"
CODE_RE = re.compile(r"^\s*(?:G-)?(\d{3})[\s-]?(\d{3})\s*$")


def parse_code(text: str) -> str | None:
    m = CODE_RE.match(text.strip()); return m.group(1) + m.group(2) if m else None


def waiting() -> bool: return WAIT.exists()


def offer_code(text: str) -> bool:
    """Called by the listener: True when the message was the awaited SMS code (consumed, not a task)."""
    c = parse_code(text) if waiting() else None
    if c: CODE.write_text(c)
    return bool(c)


def notify(job: dict, text: str) -> None:
    ch, who = job.get("channel"), job.get("sender")
    if ch and who:
        OUTBOX.mkdir(exist_ok=True); (OUTBOX / f"gmail-{time.time_ns()}.md").write_text(f"channel: {ch}\nsender: {who}\n\n{text}\n")


def launch(job: dict) -> None:
    STATE.mkdir(exist_ok=True); JOB.write_text(json.dumps(job)); JOB.chmod(0o600)
    subprocess.Popen([sys.executable, "-m", "openjames.gmail_bg"], cwd=ROOT, start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=open(LOG, "a"), stderr=subprocess.STDOUT)


def run() -> None:
    from dotenv import load_dotenv
    from . import gmail_signup as g
    from .paths import ENV
    load_dotenv(ENV)
    job = json.loads(JOB.read_text()); JOB.unlink()
    say = lambda m: print(m, flush=True)

    def ask_code(prompt, timeout_s):
        CODE.unlink(missing_ok=True); WAIT.write_text("1")
        notify(job, f"Gmail signup: Google sent an SMS code to your phone. Reply here with just the 6 digits (waiting {timeout_s // 60} min).")
        end = time.time() + timeout_s
        try:
            while time.time() < end:
                if CODE.exists(): return CODE.read_text().strip()
                time.sleep(2)
            return ""
        finally: WAIT.unlink(missing_ok=True); CODE.unlink(missing_ok=True)
    notify(job, "Starting the Gmail signup in the background. Keep chatting; I will message you if I need the SMS code.")
    try:
        r = g.signup(job["first"], job["last"], job["user"], job["bday"], job["phone"], ask_code, say=say)
        msg = f"Gmail signup: {r['status']}" + (f" ({r.get('why')})" if r.get("why") else "")
        if r["status"] == "done":
            s = g.secure_account(job["phone"], ask_code, say=say)
            msg += f"; 2-step + app password: {s['status']}" + (f" ({s.get('why')})" if s.get("why") else "")
    except Exception as e: msg = f"Gmail signup failed: {type(e).__name__}: {e}"
    say(msg); notify(job, msg)


if __name__ == "__main__": run()
