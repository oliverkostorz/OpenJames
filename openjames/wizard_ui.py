"""Setup wizard as a real window: a tiny local web app (stdlib only, 127.0.0.1, random port + one-time token)
shown in a standalone Chrome/Edge app window (or your default browser). Same result as the terminal wizard:
config.toml + .env (mode 600). Falls back to the terminal wizard when there is no display/browser.
"""
from __future__ import annotations
import importlib, json, os, platform, queue, secrets, shutil, subprocess, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from . import channels
from .config import BACKENDS, CHANNELS, Config, dump
from .paths import CONFIG, ENV
from .wizard import write_env, suggest_username

PAGE = r"""<!doctype html><meta charset=utf-8><title>OpenJames setup</title>
<style>
:root{--bg:#f5f3ee;--ink:#1d1d1f;--mut:#6b6b70;--acc:#2f5d50;--line:#dcd8cf}
@media(prefers-color-scheme:dark){:root{--bg:#1b1c1b;--ink:#ecebe6;--mut:#9a9a94;--acc:#7fc4ae;--line:#34352f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,system-ui,sans-serif}
main{max-width:640px;margin:0 auto;padding:28px 22px 80px}h1{font-size:22px;margin:0 0 4px}.sub{color:var(--mut);margin-bottom:22px}
.step{display:none}.step.on{display:block}h2{font-size:16px;margin:0 0 12px}
label.opt{display:flex;gap:10px;align-items:flex-start;border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:8px 0;cursor:pointer}
label.opt:has(input:checked){border-color:var(--acc)}small{color:var(--mut);display:block}
input[type=text],input[type=password]{width:100%;padding:9px 10px;border:1px solid var(--line);border-radius:8px;background:transparent;color:var(--ink);font:inherit}
.f{margin:12px 0}.f>span{display:block;font-size:13px;color:var(--mut);margin-bottom:4px}
.box{border:1px solid var(--line);border-radius:12px;padding:14px;margin:14px 0}
.nav{position:fixed;left:0;right:0;bottom:0;background:var(--bg);border-top:1px solid var(--line);padding:12px;display:flex;justify-content:center;gap:10px}
button{font:inherit;padding:9px 18px;border-radius:8px;border:1px solid var(--line);background:transparent;color:var(--ink);cursor:pointer}
button.p{background:var(--acc);border-color:var(--acc);color:#fff}button:disabled{opacity:.5}
.note{background:color-mix(in srgb,var(--acc) 12%,transparent);border-radius:10px;padding:10px 12px;margin:10px 0;white-space:pre-wrap}
.err{color:#c0392b}.ok{color:var(--acc)}.up{display:flex;gap:8px;align-items:center}.up button{padding:3px 9px}
</style><main>
<h1>OpenJames setup</h1><div class=sub>Nothing leaves this computer. Secrets are stored in <code>.env</code> (private, gitignored).</div>
<div id=s1 class="step on"><h2>1. How do you want to talk to your assistant?</h2><div id=chs></div></div>
<div id=s2 class=step><h2>2. Details per channel</h2><div id=chdetails></div></div>
<div id=s3 class=step><h2>3. Which AI should power it? (order = fallback)</h2><div id=bes></div><div id=bedetails></div></div>
<div id=s4 class=step><h2>4. Own Gmail address for the assistant (optional)</h2>
 <div class=note>Opens Chrome and signs up like a person would. One attempt per phone number. If Google asks for an ID or video check, it stops and tells you. You can skip this.</div>
 <label class=opt><input type=checkbox id=gm><span>Create a Gmail account for my assistant now</span></label>
 <div id=gmf style=display:none>
  <div class=f><span>First name</span><input type=text id=g_first></div><div class=f><span>Last name</span><input type=text id=g_last></div>
  <div class=f><span>Username (before @gmail.com, leave empty to suggest one)</span><input type=text id=g_user></div>
  <div class=f><span>Birthday (YYYY-MM-DD)</span><input type=text id=g_bday placeholder=1990-01-31></div>
  <div class=f><span>Phone number you control (+country code)</span><input type=text id=g_phone></div></div></div>
<div id=s5 class=step><h2>Done</h2><div id=done></div></div>
<div class=nav><button id=back>Back</button><button class=p id=next>Next</button></div></main>
<script>
const T=new URLSearchParams(location.search).get('t');let M,cur=1,order=[],gmPoll=null;
const $=id=>document.getElementById(id),api=(p,b)=>fetch('/api/'+p+'?t='+T,b?{method:'POST',body:JSON.stringify(b)}:{}).then(r=>r.json());
const sel=()=>[...document.querySelectorAll('#chs input:checked')].map(i=>i.value);
function show(n){cur=n;for(let i=1;i<=5;i++)$('s'+i).classList.toggle('on',i==n);$('back').style.visibility=n>1&&n<5?'visible':'hidden';
 $('next').textContent=n==4?'Finish setup':n==5?'Close':'Next';$('next').disabled=false;if(n==2)details();if(n==3)bedetails()}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function details(){$('chdetails').innerHTML=sel().map(c=>{const m=M.channels.find(x=>x.name==c);
 return `<div class=box data-c=${c}><b>${c}</b><div class=note>${esc(m.help||'No credentials needed.')}</div>`+
 m.env_keys.map(k=>`<div class=f><span>${k}</span><input type=password data-k="${k}" autocomplete=off></div>`).join('')+
 (m.discover?`<div class=f><button data-d=${c}>Detect my id automatically</button> <span class=ok id=d_${c}></span><small>Click, then message your bot from your account.</small></div>`:'')+
 `<div class=f><span>${esc(m.id_hint)} (only this one is accepted)</span><input type=text id=who_${c}></div>`+
 (c=='imessage'?`<div class=f><button id=imcheck>Check access now</button> <button id=imopen>Open Full Disk Access settings</button><div id=imres class=note style=display:none></div></div>`:'')+`</div>`}).join('');
 document.querySelectorAll('[data-d]').forEach(b=>b.onclick=async()=>{const c=b.dataset.d,sec={};document.querySelectorAll(`[data-c=${c}] input[data-k]`).forEach(i=>sec[i.dataset.k]=i.value);
  $('d_'+c).textContent='waiting up to 2 min for your message...';const r=await api('discover',{channel:c,secrets:sec});$('d_'+c).textContent=r.who?'detected '+r.who:(r.error||'nothing received, type it below');if(r.who)$('who_'+c).value=r.who});
 if($('imcheck')){$('imcheck').onclick=async()=>{const r=await api('imessage',{});$('imres').style.display='block';$('imres').textContent=r.ok?'Access works.':r.error};$('imopen').onclick=()=>api('imessage',{open:true})}}
function bedetails(){$('bes').innerHTML=M.backends.map(b=>`<label class=opt><input type=checkbox value=${b.name}><span><b>${b.name}</b><small>${esc(b.note)}</small></span></label>`).join('');
 document.querySelectorAll('#bes input').forEach(i=>i.onchange=()=>{order=order.filter(x=>x!=i.value);if(i.checked)order.push(i.value);bedetails2()});bedetails2()}
function bedetails2(){$('bedetails').innerHTML=(order.length?`<div class=note>Priority: ${order.map((o,i)=>(i+1)+'. '+o).join('  ')} (tick in the order you want)</div>`:'')+
 order.map(b=>{const m=M.backends.find(x=>x.name==b);return m.env_keys.map(k=>`<div class=f><span>${b}: ${k}</span><input type=password data-bk="${k}" autocomplete=off></div>`).join('')}).join('')}
$('gm').onchange=()=>$('gmf').style.display=$('gm').checked?'block':'none';
$('back').onclick=()=>show(cur-1);
$('next').onclick=async()=>{
 if(cur==1){if(!sel().length)return alert('Pick at least one channel.');show(2)}
 else if(cur==2){for(const c of sel())if(!$('who_'+c).value.trim())return alert('Please enter your id for '+c+'.');show(3)}
 else if(cur==3){if(!order.length)return alert('Pick at least one AI backend.');show(4)}
 else if(cur==4){$('next').disabled=true;const channels={},secrets={},who={};
  sel().forEach(c=>{who[c]=$('who_'+c).value.trim()});document.querySelectorAll('input[data-k],input[data-bk]').forEach(i=>{if(i.value)secrets[i.dataset.k||i.dataset.bk]=i.value});
  const r=await api('save',{channels:sel(),backends:order,who,secrets});show(5);let h='<div class="note ok">Saved. Settings are in config.toml and .env.</div>';
  const first=sel()[0];h+='<div class=box><b>How to talk to your assistant</b><div class=note>'+esc(r.how)+'</div></div>';
  h+='<div class=box><b>Status</b><div class=note>'+(r.started?'Background service installed and running. Nothing else to do.':'Not running yet: see the message below, then run in a terminal:\n  uv run openjames deploy')+'</div></div>';
  if(r.warnings.length)h+='<div class=err>'+r.warnings.map(esc).join('<br>')+'</div>';$('done').innerHTML=h;
  if($('gm').checked)gmail()}
 else window.close()};
async function gmail(){const b={first:$('g_first').value,last:$('g_last').value,user:$('g_user').value,bday:$('g_bday').value,phone:$('g_phone').value};
 $('done').insertAdjacentHTML('beforeend','<div class=box><b>Gmail signup</b><div id=gmlog class=note>starting...</div><div id=gmcode style=display:none class=f><span>SMS code from Google</span><input type=text id=code> <button id=sendcode>Send</button></div></div>');
 $('sendcode').onclick=()=>{api('code',{code:$('code').value});$('gmcode').style.display='none'};
 const r0=await api('gmail',b);if(r0.error){$('gmlog').textContent=r0.error;return}
 gmPoll=setInterval(async()=>{const s=await api('gmail_status');$('gmlog').textContent=s.log.join('\n');$('gmcode').style.display=s.need_code?'block':'none';if(s.done)clearInterval(gmPoll)},1500)}
(async()=>{M=await api('meta');$('chs').innerHTML=M.channels.map(c=>`<label class=opt><input type=checkbox value=${c.name} ${c.ok?'':'disabled'}><span><b>${c.name}</b><small>${esc(c.note)}</small></span></label>`).join('');show(1)})();
</script>
"""


class State:
    token = secrets.token_urlsafe(16)
    log: list = []
    need_code = False
    done = True
    codes: "queue.Queue[str]" = queue.Queue()
    phone = ""


def meta() -> dict:
    chs = []
    for c in CHANNELS:
        ch = channels.get(c)
        note = "needs macOS" if "darwin" in ch.platforms and platform.system() != "Darwin" else ("no credentials needed" if not ch.env_keys else "needs: " + ", ".join(ch.env_keys))
        chs.append(dict(name=c, ok="needs macOS" != note, note=note, help=ch.help, env_keys=ch.env_keys, id_hint=ch.id_hint,
                        discover=type(ch).discover_sender is not channels.Channel.discover_sender))
    bes = []
    for b in BACKENDS:
        keys = importlib.import_module(f"openjames.backends.{b}").ENV_KEYS
        cli = {"claude_code": "claude", "codex": "codex", "gemini": "gemini"}.get(b)
        bes.append(dict(name=b, env_keys=keys, note=(f"CLI {'found' if shutil.which(cli) else 'NOT found'}, uses your subscription" if cli else "paid API key")))
    return dict(channels=chs, backends=bes)


HOW = {
    "imessage": "Open the Messages app and write to YOURSELF (your own number or Apple ID, the 'note to self' chat). "
                "Your assistant answers in the same chat; its replies start with a robot emoji. "
                "Before that works: Full Disk Access for the terminal and Messages signed in. "
                "Use the exact number/Apple ID entered in setup; the first reply can take a few seconds (she checks every 3 s).",
    "telegram": "Open your bot in Telegram and send it a message. It answers there.",
    "email": "Write an email to the assistant's address from your own address. It replies by email.",
    "ntfy": "Publish to your IN topic from the ntfy app; answers appear on your OUT topic.",
}


def save(d: dict) -> dict:
    cfg = Config(channels=d["channels"], backends=d["backends"], allowed_senders={c: [w.lower()] for c, w in d["who"].items() if w})
    if d.get("secrets"): write_env({k: v for k, v in d["secrets"].items() if v})
    CONFIG.write_text(dump(cfg))
    warns = []
    if "imessage" in cfg.channels:
        os.environ.setdefault("HOME", str(os.path.expanduser("~")))
        err = channels.get("imessage").check()
        if err: warns.append(err)
    dep = {}
    if d.get("deploy", True):
        from . import deploy
        dep = deploy.install()
        warns += dep["notes"]
        if not dep["ok"]: warns.append(f"Could not start the background service: {dep.get('why')}. Run `uv run openjames deploy` in a terminal to retry.")
    started = dep.get("ok")
    how = (("She is already running in the background and restarts by herself after every reboot. Now message her:\n\n") if started else
           ("FIRST start her: open a terminal in this folder and run `uv run openjames deploy`. Then message her:\n\n")) + "\n\n".join(f"{c}: {HOW.get(c, 'Message the assistant on this channel from your allow-listed account.')}" for c in cfg.channels)
    return dict(ok=True, how=how, warnings=warns, started=bool(started))


def discover(channel: str, secs: dict) -> dict:
    os.environ.update({k: v for k, v in secs.items() if v})
    try: return dict(who=channels.get(channel).discover_sender() or "")
    except Exception as e: return dict(error=f"auto-detect failed ({type(e).__name__}); type your id instead")


def gmail_run(b: dict) -> None:
    from . import gmail_signup as g
    S = State; S.log, S.done, S.need_code = ["starting..."], False, False
    say = lambda m: S.log.append(str(m))

    def ask_code(prompt, timeout_s):
        S.need_code = True; say(prompt)
        try: return S.codes.get(timeout=timeout_s)
        except queue.Empty: return ""
        finally: S.need_code = False
    try:
        r = g.signup(b["first"], b["last"], b["user"], b["bday"], b["phone"], ask_code, say=say)
        say(f"-> {r['status']}" + (f": {r.get('why')}" if r.get("why") else ""))
        if r["status"] == "done":
            say("Now 2-step verification and an app password for the email channel ...")
            s = g.secure_account(b["phone"], ask_code, say=say)
            say(f"-> {s['status']}" + (f" at {s.get('step')}: {s.get('why')}" if s.get("why") else " (saved to .env)"))
    except Exception as e: say(f"error: {type(e).__name__}: {e}")
    S.done = True


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _send(self, code, body, ctype="application/json"):
        raw = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(code); self.send_header("Content-Type", ctype + "; charset=utf-8"); self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(raw)

    def _auth(self):
        u = urlparse(self.path); return u, parse_qs(u.query).get("t", [""])[0] == State.token and self.headers.get("Host", "").startswith("127.0.0.1")

    def do_GET(self):
        u, ok = self._auth()
        if not ok: return self._send(403, {"error": "forbidden"})
        if u.path == "/": return self._send(200, PAGE, "text/html")
        if u.path == "/api/meta": return self._send(200, meta())
        if u.path == "/api/gmail_status": return self._send(200, dict(log=State.log, need_code=State.need_code, done=State.done))
        self._send(404, {})

    def do_POST(self):
        u, ok = self._auth()
        if not ok: return self._send(403, {"error": "forbidden"})
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
        try:
            if u.path == "/api/save": return self._send(200, save(body))
            if u.path == "/api/discover": return self._send(200, discover(body["channel"], body.get("secrets", {})))
            if u.path == "/api/imessage":
                if body.get("open") and platform.system() == "Darwin": subprocess.run(["open", channels.get("imessage").SETTINGS_URL])
                err = channels.get("imessage").check()
                return self._send(200, dict(ok=not err, error=err))
            if u.path == "/api/gmail":
                if not all(body.get(k, "").strip() for k in ("first", "last", "bday", "phone")):
                    return self._send(200, dict(error="Please fill first name, last name, birthday and phone."))
                body["user"] = body.get("user", "").strip() or suggest_username(body["first"], body["last"])
                threading.Thread(target=gmail_run, args=(body,), daemon=True).start(); return self._send(200, dict(ok=True, user=body["user"]))
            if u.path == "/api/code": State.codes.put(body.get("code", "").strip()); return self._send(200, dict(ok=True))
        except Exception as e: return self._send(500, dict(error=f"{type(e).__name__}: {e}"))
        self._send(404, {})


def open_window(url: str) -> None:
    """Standalone app window (no tabs/address bar) in Chrome/Edge when present, else the default browser."""
    if platform.system() == "Darwin":
        for app in ("Google Chrome", "Microsoft Edge", "Chromium"):
            if subprocess.run(["open", "-Ra", app], capture_output=True).returncode == 0:
                subprocess.Popen(["open", "-na", app, "--args", f"--app={url}", "--window-size=720,820"]); return
    else:
        for exe in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            if shutil.which(exe): subprocess.Popen([exe, f"--app={url}", "--window-size=720,820"]); return
    webbrowser.open(url)


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    url = f"http://127.0.0.1:{srv.server_address[1]}/?t={State.token}"
    print(f"OpenJames setup window: {url}\n(Close the window and press Ctrl+C here when you are done.)")
    open_window(url)
    try: srv.serve_forever()
    except KeyboardInterrupt: print("bye")
