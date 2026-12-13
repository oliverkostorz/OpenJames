"""iMessage on macOS: read ~/Library/Messages/chat.db (needs Full Disk Access for the terminal/launchd job), send via Messages.app."""
from __future__ import annotations
import pathlib, sqlite3, subprocess
from . import Channel, Message

DB = pathlib.Path.home() / "Library/Messages/chat.db"
# 1:1 chat by id works for the self-chat too (buddy lookup of your own number often delivers nothing); buddy is the fallback
SEND = ('on run {who, body}\ntell application "Messages"\n'
        'try\nsend body to chat id ("iMessage;-;" & who)\non error\n'
        'send body to buddy who of (1st account whose service type = iMessage)\nend try\nend tell\nend run')


class IMessage(Channel):
    name = "imessage"
    env_keys = []
    platforms = ["darwin"]
    help = ("No credentials. Two one-time steps: (1) System Settings > Privacy & Security > Full Disk Access: "
            "add your terminal app (and later the Python the background job uses); (2) open Messages and sign in. "
            "HOW TO TALK TO IT: in Messages, write to YOURSELF (your own number/Apple ID, the 'note to self' chat). "
            "Replies arrive in the same chat, starting with the robot emoji.")
    id_hint = "your own phone number (+49...) or Apple ID email as it appears in Messages"
    MARK = "\U0001F916 "                                   # prefix of every reply: lets us ignore our own texts in the self-chat
    SETTINGS_URL = "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"

    def __init__(self, db=DB): self.db = db; self.last = None

    def _q(self, sql, args=()):
        con = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        try: return con.execute(sql, args).fetchall()
        finally: con.close()

    def check(self):
        try: self._q("select max(ROWID) from message"); return None
        except Exception as e:
            return (f"cannot read chat.db ({type(e).__name__}). Fix: System Settings > Privacy & Security > Full Disk Access, "
                    "switch on your terminal app, QUIT and reopen the terminal, then run `uv run openjames doctor` again. "
                    "(Messages must also be signed in.)")

    @staticmethod
    def _body(text, blob):
        """macOS 13+ often leaves `text` empty and keeps the message in the attributedBody blob."""
        if text: return text
        if not blob: return None
        try:
            tail = bytes(blob).split(b"NSString", 1)[1][5:]
            n, off = (int.from_bytes(tail[1:3], "little"), 3) if tail[0] == 0x81 else (tail[0], 1)
            return tail[off:off + n].decode("utf-8", "ignore") or None
        except Exception: return None

    @staticmethod
    def _norm(x): return "".join(x.split()).lower()        # "+49 151 123" == "+49151123"

    def poll(self):
        if self.last is None:                            # start from "now": never replay history
            self.last = self._q("select coalesce(max(ROWID),0) from message")[0][0]; return []
        # inbound from the principal, plus what the principal types in the self-chat ('note to self': is_from_me=1);
        # our own replies start with MARK and are skipped
        # the self-chat can carry handle_id 0 on outgoing rows, so fall back to the 1:1 chat's identifier
        rows = self._q("select m.ROWID, coalesce(h.id, c.chat_identifier), m.text, m.attributedBody, m.is_from_me from message m "
                       "left join handle h on h.ROWID = m.handle_id "
                       "left join chat_message_join j on j.message_id = m.ROWID left join chat c on c.ROWID = j.chat_id "
                       "where m.ROWID > ? order by m.ROWID", (self.last,))
        if rows: self.last = rows[-1][0]
        out = []
        for _, h, t, blob, mine in rows:
            body = self._body(t, blob)
            if not body or body.startswith(self.MARK) or not h: continue
            known = {self._norm(a): a for a in self.allowed}
            who = known.get(self._norm(h), self._norm(h))        # report the principal exactly as configured
            if mine and self._norm(h) not in known: continue     # outbound to someone else: not for us
            out.append(Message("imessage", who, body))
        return out

    def send(self, to, text):
        subprocess.run(["osascript", "-e", SEND, to, self.MARK + text], check=True, timeout=30)


CHANNEL = IMessage
