import os, httpx
from . import Unavailable, Exhausted
from .. import toolloop, model_fallback

ENV_KEYS = ["OPENROUTER_KEY"]
TOOL_LOOP = True


def run(system, prompt, allowed=None):
    key = os.environ.get("OPENROUTER_KEY")
    if not key: raise Unavailable("OPENROUTER_KEY not set")

    def post(msgs, sch):
        body = {"model": model_fallback.resolve(os.environ.get("OPENJAMES_OPENROUTER_MODEL", "anthropic/claude-sonnet-4.5")), "messages": msgs}
        if sch: body["tools"] = sch
        def send(): return httpx.post("https://openrouter.ai/api/v1/chat/completions", headers={"Authorization": f"Bearer {key}"}, timeout=300, json=body)
        r = send()
        if r.is_error:
            try: msg = r.json().get("error", {}).get("message", "")
            except ValueError: msg = r.text
            if model_fallback.is_retired(r.status_code, msg):
                new = model_fallback.successor(body["model"])
                if new: body["model"] = new; r = send()
        if r.status_code in (402, 429): raise Exhausted("openrouter")
        r.raise_for_status()
        return r.json()["choices"][0]["message"]
    return toolloop.openai_loop(post, system, prompt, allowed)
