"""json_query: pull fields out of JSON / JSONL text or a repo file without a shell (no jq).

Pure, read-only. Files must be inside the repo, outside state/, private/, .env* and keys."""
import json
import re
from pathlib import Path

from openjames import paths
ROOT = paths.ROOT
_DENY = ("state", ".git", "private")
MAX_OUT = 8000

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "json_query",
        "description": (
            "Query JSON or JSONL (one object per line) given as `text` or a repo `file`. `path` is a dotted "
            "expression: `a.b`, `items[0].id`, `items[*].name` (all elements), `a.keys()`, `items.len()`. "
            "JSONL input is treated as a list. Optional `where` 'key=value' keeps only list elements whose "
            "(dotted) key equals value as text. Returns compact JSON, capped. Use for *.jsonl, API replies, "
            "config files instead of reading them whole."),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "e.g. 'results[*].title'; empty = whole document"},
                "text": {"type": "string"},
                "file": {"type": "string", "description": "repo-relative path"},
                "where": {"type": "string", "description": "key=value filter on list elements"},
                "limit": {"type": "integer", "description": "max list elements returned (default 50)"},
            },
        },
    },
}


def _load(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        rows = []
        for i, ln in enumerate(text.splitlines(), 1):
            if ln.strip():
                try:
                    rows.append(json.loads(ln))
                except json.JSONDecodeError:
                    raise ValueError(f"not JSON/JSONL (line {i})")
        if not rows:
            raise ValueError("empty input")
        return rows


def _tokens(path):
    out = []
    for part in filter(None, path.split(".")):
        m = re.fullmatch(r"([^\[\]()]*)((?:\[(?:\d+|\*)\])*)", part)
        if part in ("keys()", "len()"):
            out.append(("fn", part[:-2]))
        elif m:
            if m.group(1):
                out.append(("key", m.group(1)))
            out += [("idx", i) for i in re.findall(r"\[(\d+|\*)\]", m.group(2))]
        else:
            raise ValueError(f"bad path segment: {part}")
    return out


def _get(node, key):
    return node.get(key) if isinstance(node, dict) else None


def _apply(node, toks):
    cur, spread = node, False
    for kind, v in toks:
        if kind == "fn":
            cur = ([_fn(x, v) for x in cur] if spread else _fn(cur, v))
        elif kind == "key":
            cur = [_get(x, v) for x in cur] if spread else _get(cur, v)
        elif v == "*":
            if not isinstance(cur, list):
                return None
            spread = True
        else:
            if spread:
                cur = [x[int(v)] if isinstance(x, list) and int(v) < len(x) else None for x in cur]
            else:
                cur = cur[int(v)] if isinstance(cur, list) and int(v) < len(cur) else None
    return cur


def _fn(x, name):
    if name == "keys":
        return list(x) if isinstance(x, dict) else None
    return len(x) if isinstance(x, (list, dict, str)) else None


def _text_of(file):
    p = (ROOT / file).resolve()
    rel = p.relative_to(ROOT)
    if rel.parts[0] in _DENY or p.name.startswith(".env") or "key" in p.name.lower() and p.suffix in ("", ".pem"):
        raise ValueError("path not allowed")
    if p.stat().st_size > 5_000_000:
        raise ValueError("file over 5 MB")
    return p.read_text(errors="replace")


def run(arguments):
    try:
        if arguments.get("file"):
            text = _text_of(arguments["file"])
        else:
            text = arguments.get("text") or ""
        if not text.strip():
            return "ERROR: give `text` or `file`"
        data = _load(text)
        where = arguments.get("where")
        if where:
            k, _, val = where.partition("=")
            kt = _tokens(k)
            data = [x for x in (data if isinstance(data, list) else [data])
                    if str(_apply(x, kt)) == val]
        res = _apply(data, _tokens(arguments.get("path") or ""))
        limit = int(arguments.get("limit") or 50)
        note = ""
        if isinstance(res, list) and len(res) > limit:
            note = f"\n[{len(res)} items, showing {limit}]"
            res = res[:limit]
        out = json.dumps(res, ensure_ascii=False, default=str)
        if len(out) > MAX_OUT:
            out = out[:MAX_OUT] + f"…[truncated, {len(out)} chars]"
        return out + note
    except Exception as e:
        return f"ERROR: {e}"
