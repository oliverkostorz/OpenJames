"""csv_query: filter, sort and aggregate CSV/TSV text or a repo file without a shell.

Pure, read-only. Files must be inside the repo, outside state/, private/, .env* and .git."""
import csv
import io
from openjames import paths
ROOT = paths.ROOT
_DENY = ("state", "private", ".git")
MAX_OUT = 8000

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "csv_query",
        "description": (
            "Query CSV/TSV given as `text` or a repo `file` (first row = header; delimiter auto-detected). "
            "`where` 'col=value' (exact, case-insensitive), 'col~sub' (contains), 'col>n'/'col<n' (numeric); "
            "`select` comma list of columns; `sort` column (prefix '-' = descending, numeric when possible); "
            "`agg` 'sum|avg|min|max|count:col' over the matching rows; `limit` rows (default 50). "
            "Returns JSON rows (or the aggregate), capped."),
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "file": {"type": "string", "description": "repo-relative path"},
                "where": {"type": "string"},
                "select": {"type": "string"},
                "sort": {"type": "string"},
                "agg": {"type": "string"},
                "limit": {"type": "integer"},
            },
        },
    },
}


def _num(v):
    try:
        return float(str(v).replace(",", "").replace("'", "").strip())
    except ValueError:
        return None


def _read(args):
    if args.get("text"):
        return args["text"]
    f = args.get("file")
    if not f:
        raise ValueError("text or file required")
    p = (ROOT / f).resolve()
    rel = p.relative_to(ROOT)
    if rel.parts[0] in _DENY or any(x.startswith(".env") for x in rel.parts):
        raise PermissionError("path not allowed")
    if not p.is_file() or p.stat().st_size > 5_000_000:
        raise ValueError("not a file or >5 MB")
    return p.read_text(errors="replace")


def _match(row, cond):
    for op in (">", "<", "~", "="):
        if op in cond:
            col, val = cond.split(op, 1)
            col, val = col.strip(), val.strip()
            if col not in row:
                raise ValueError(f"unknown column {col}")
            cell = row[col] or ""
            if op == "=":
                return cell.strip().lower() == val.lower()
            if op == "~":
                return val.lower() in cell.lower()
            a, b = _num(cell), _num(val)
            if a is None or b is None:
                return False
            return a > b if op == ">" else a < b
    raise ValueError("where needs col=value, col~sub, col>n or col<n")


def run(arguments):
    try:
        text = _read(arguments)
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.DictReader(io.StringIO(text), dialect=dialect))
        if not rows:
            raise ValueError("no data rows")
        cols = list(rows[0].keys())
        if arguments.get("where"):
            rows = [r for r in rows if _match(r, arguments["where"])]
        s = arguments.get("sort")
        if s:
            col = s.lstrip("-")
            if col not in cols:
                raise ValueError(f"unknown column {col}")
            nums = [_num(r[col]) for r in rows]
            if all(n is not None for n in nums):
                keyed = list(zip(nums, rows))
            else:
                keyed = [((r[col] or "").lower(), r) for r in rows]
            keyed.sort(key=lambda t: t[0], reverse=s.startswith("-"))
            rows = [r for _, r in keyed]
        agg = arguments.get("agg")
        if agg:
            fn, _, col = agg.partition(":")
            if col not in cols:
                raise ValueError(f"unknown column {col}")
            if fn == "count":
                return str(len(rows))
            vals = [n for n in (_num(r[col]) for r in rows) if n is not None]
            if not vals:
                return "ERROR: no numeric values"
            res = {"sum": sum(vals), "avg": sum(vals) / len(vals), "min": min(vals), "max": max(vals)}.get(fn)
            if res is None:
                raise ValueError("agg must be sum|avg|min|max|count:col")
            return f"{res:g}" + f" ({len(vals)} values)"
        sel = [c.strip() for c in arguments["select"].split(",")] if arguments.get("select") else cols
        for c in sel:
            if c not in cols:
                raise ValueError(f"unknown column {c}")
        lim = int(arguments.get("limit") or 50)
        out = [{c: r[c] for c in sel} for r in rows[:lim]]
        import json
        txt = json.dumps(out, ensure_ascii=False)
        if len(txt) > MAX_OUT:
            txt = txt[:MAX_OUT] + "…[truncated]"
        if len(rows) > lim:
            txt += f"\n[{len(rows)} rows, showing {lim}]"
        return txt
    except (ValueError, PermissionError) as e:
        return f"ERROR: {e}"
