import sys, pathlib, sqlite3, tempfile, email as _e
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from openjames import channels, config
from openjames.channels import email as em, imessage as im, _http

# every channel loads, is real (no stubs) and documents its setup
for c in config.CHANNELS:
    ch = channels.get(c); assert ch.help or not ch.env_keys, c

# email: provider presets and DMARC gate
assert em.hosts("a@gmail.com", {}) == ("imap.gmail.com", "smtp.gmail.com")
assert em.hosts("a@corp.io", {"EMAIL_SMTP_HOST": "x"}) == ("imap.corp.io", "x")
ok = _e.message_from_string("Authentication-Results: mx; dmarc=pass\nFrom: a@b\n\nhi")
bad = _e.message_from_string("From: a@b\n\nhi")
assert em.authenticated(ok) and not em.authenticated(bad) and em.text_of(ok).strip() == "hi"

# imessage: skips history, then yields only new inbound texts
d = pathlib.Path(tempfile.mkdtemp()) / "chat.db"
con = sqlite3.connect(d)
con.executescript("create table handle(ROWID integer primary key, id text);create table chat(ROWID integer primary key, chat_identifier text);create table chat_message_join(chat_id int, message_id int);"
                  "create table message(ROWID integer primary key, handle_id int, text text, attributedBody blob, is_from_me int);"
                  "insert into handle values(1,'+491');insert into message values(1,1,'old',null,0);")
con.commit()
ch = im.IMessage(d); assert ch.poll() == []
con.execute("insert into message values(2,1,'new',null,0)"); con.execute("insert into message values(3,1,'mine',null,1)"); con.commit()
assert [(m.sender, m.text) for m in ch.poll()] == [("+491", "new")] and ch.poll() == []
# self-chat ('note to self'): own typing is accepted once the principal is bound, our own marked replies never
ch.bind(["+491"])
con.execute("insert into message values(4,1,'hi me',null,1)"); con.execute("insert into message values(5,1,?,null,1)", (im.IMessage.MARK + "reply",))
con.execute("insert into message values(6,1,null,?,0)", (b"\x01+NSString\x01\x94\x84\x01+\x05hello\x86",)); con.commit()
assert [m.text for m in ch.poll()] == ["hi me", "hello"], "self-chat + attributedBody"
# outgoing self-chat row without a handle (handle_id 0) is matched through its chat; spaces in the number don't matter
ch.bind(["+49 1 2"]); con.execute("insert into chat values(1,'+4912')"); con.execute("insert into message values(7,0,'nohandle',null,1)")
con.execute("insert into chat_message_join values(1,7)"); con.commit()
assert [m.text for m in ch.poll()] == ["nohandle"], "handle-less self-chat row"

# fake HTTP transport for the REST channels
calls = []
def fake(responses):
    def call(method, url, **kw):
        calls.append((method, url, kw)); return responses(method, url, kw)
    return call

from openjames.channels import telegram, discord, slack, matrix, _twilio
import os; os.environ.update(TELEGRAM_BOT_TOKEN="t", DISCORD_BOT_TOKEN="d", SLACK_BOT_TOKEN="s", MATRIX_HOMESERVER="https://h",
    MATRIX_ACCESS_TOKEN="m", TWILIO_ACCOUNT_SID="AC", TWILIO_AUTH_TOKEN="x", TWILIO_FROM="+1", TWILIO_WHATSAPP_FROM="+2")

telegram.call = fake(lambda *a: {"result": [{"update_id": 5, "message": {"chat": {"type": "private"}, "from": {"id": 42}, "text": "yo"}}]})
t = telegram.Telegram(); assert t.discover_sender(5) == "42" and t.offset == 6
assert [(m.sender, m.text) for m in t.poll()] == [("42", "yo")]

discord.call = fake(lambda m, u, k: {"id": "9"} if m == "POST" else
                    ([{"id": "3", "author": {"id": "7"}, "content": "hi"}] if "after" in k["params"] else [{"id": "2", "author": {"id": "7"}, "content": "old"}]))
dc = discord.Discord(); dc.bind(["7"]); assert dc.poll() == []
discord.call = fake(lambda m, u, k: [{"id": "3", "author": {"id": "7"}, "content": "hi"}, {"id": "4", "author": {"id": "bot"}, "content": "x"}])
assert [m.text for m in dc.poll()] == ["hi"]

slack.call = fake(lambda m, u, k: {"ok": True, "channels": [{"id": "D1", "user": "U1"}, {"id": "D2", "user": "U2"}]} if "list" in u else
                  {"ok": True, "messages": [{"ts": "2", "user": "U1", "text": "b"}, {"ts": "1", "user": "U1", "text": "a"}]})
sl = slack.Slack(); sl.bind(["U1"]); assert [m.text for m in sl.poll()] == ["a", "b"]

def mx(m, u, k):
    if u.endswith("whoami"): return {"user_id": "@bot:h"}
    return {"next_batch": "n", "rooms": {"join": {"!r:h": {"timeline": {"events": [
        {"type": "m.room.message", "sender": "@Me:h", "content": {"msgtype": "m.text", "body": "hey"}}]}}}}}
matrix.call = fake(mx); mt = matrix.Matrix(); assert mt.poll() == []     # first sync = history
assert [(m.sender, m.text) for m in mt.poll()] == [("@me:h", "hey")] and mt.rooms["@me:h"] == "!r:h"

from openjames.channels import ntfy
class NR:
    def __init__(s, t=""): s.text = t
    def raise_for_status(s): pass
sent = []
def nreq(self, method, url, **kw):
    if method == "POST": sent.append((url, kw["content"])); return NR()
    return NR('{"id":"a1","event":"open"}\n{"id":"a2","event":"message","message":"ping"}\n')
ntfy.Ntfy._req = nreq; os.environ.update(NTFY_TOPIC_IN="in1", NTFY_TOPIC_OUT="out1")
nt = ntfy.Ntfy(); assert [(m.sender, m.text) for m in nt.poll()] == [("ntfy", "ping")] and nt.since == "a2"
nt.send("ntfy", "x" * 8000); assert len(sent) == 3 and sent[0][0].endswith("/out1")

import datetime as dt
now = dt.datetime.now(dt.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S %z")
_twilio.call = fake(lambda m, u, k: {"messages": [{"sid": "1", "direction": "inbound", "from": "whatsapp:+49", "body": "w", "date_sent": now}]})
from openjames.channels import whatsapp
w = whatsapp.WhatsApp(); w.started -= dt.timedelta(minutes=1)
assert [(m.sender, m.text) for m in w.poll()] == [("+49", "w")] and w.poll() == []
print("ok")

# voice memos: allow-listed sender only, transcript becomes the task text; no backend => honest note
from openjames import media
import openjames.channels.telegram as tg
assert media.is_audio("a.ogg") and media.is_audio("x", "audio/mpeg") and not media.is_audio("a.pdf", "application/pdf")
tmp = pathlib.Path(tempfile.mkdtemp()); tg.INBOX = tmp
class R:
    content = b"OggS"; 
    def raise_for_status(self): pass
tg.httpx.get = lambda *a, **k: R()
tg.call = fake(lambda m, u, kw: {"result": [{"update_id": 9, "message": {"from": {"id": 42}, "voice": {"file_id": "f", "file_unique_id": "u"}}}]}
               if "getUpdates" in u else {"result": {"file_path": "voice/f.oga"}})
t = tg.Telegram(); t.bind(["42"])
media.transcribe = lambda p: "buy milk"
assert t.poll()[0].text == "[voice memo, transcribed]\nbuy milk" and list(tmp.glob("files/*.oga"))
t = tg.Telegram(); t.bind(["7"]); t.offset = 0; assert t.poll() == [] and len(list(tmp.glob("files/*"))) == 1  # stranger: nothing fetched
def nostt(p): raise RuntimeError("no speech-to-text backend")
media.transcribe = nostt
t = tg.Telegram(); t.bind(["42"]); assert "not transcribed" in t.poll()[0].text
print("voice ok")

# voice memos / attachments on the non-Telegram channels (STT backend absent -> honest note, file still saved)
import json, subprocess
from openjames import media
from email.message import EmailMessage as _EM
os.environ.pop("OPENAI_API_KEY", None); os.environ["OPENJAMES_STT"] = "whisper-cli-missing"
media.transcribe = lambda p: "hello from voice"
em_ = _EM(); em_["From"] = "me@x.io"; em_["Authentication-Results"] = "mx; dmarc=pass"; em_.set_content("see audio")
em_.add_attachment(b"RIFFxx", maintype="audio", subtype="ogg", filename="memo.ogg")
txt = em.attachments_of(em_); assert "voice memo, transcribed" in txt and "hello from voice" in txt, txt
em_.add_attachment(b"%PDF", maintype="application", subtype="pdf", filename="a.pdf"); assert "[file received:" in em.attachments_of(em_)
from openjames.channels import signal as sg
import tempfile as _tf
ad = pathlib.Path(_tf.mkdtemp()); (ad / "att1").write_bytes(b"x"); os.environ["SIGNAL_ATTACHMENT_DIR"] = str(ad)
s = sg.Signal(); s.allowed = ["+49"]
assert "hello from voice" in s._attachments({"attachments": [{"id": "att1", "contentType": "audio/aac"}]}, "+49")
assert s._attachments({"attachments": [{"id": "att1", "contentType": "audio/aac"}]}, "+00") is None
print("media channels ok")
