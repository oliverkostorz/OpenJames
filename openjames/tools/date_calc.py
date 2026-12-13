"""date_calc: exact date/time arithmetic so the model never computes weekdays, deadlines or time zones in its head.

Pure, offline, read-only (stdlib zoneinfo)."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "date_calc",
        "description": (
            "Exact date arithmetic. action=info (weekday, ISO week, day of year, days from today for `date`); "
            "add (`date` + `days`/`weeks`/`months`; business=true counts Mon-Fri only); "
            "diff (`date` to `to`: calendar days, weeks, business days); "
            "convert (`date` as 'YYYY-MM-DD HH:MM' in tz `from_tz` to `to_tz`, IANA names e.g. Europe/Berlin, Australia/Sydney). "
            "holidays (list public holidays of `year` for `region` ch|uk|de|nsw; diff with `region` skips them). "
            "parse (`text` relative phrase -> date, relative to `date`/today: today, tomorrow, next friday, this monday, in 3 weeks, 2 days ago, end of month, first monday of december). "
            "`date` defaults to today. Use instead of mental date math."),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["info", "add", "diff", "convert", "holidays", "parse"]},
                "year": {"type": "integer", "description": "holidays: year (default this year)"},
                "region": {"type": "string", "enum": ["ch", "uk", "de", "nsw"], "description": "holidays/diff: public holidays (ch Switzerland national, uk England/Wales, de Germany national, nsw New South Wales); diff then excludes them from business days"},
                "text": {"type": "string", "description": "parse: English relative date phrase"},
                "date": {"type": "string", "description": "YYYY-MM-DD (convert: 'YYYY-MM-DD HH:MM')"},
                "to": {"type": "string", "description": "diff: end date YYYY-MM-DD"},
                "days": {"type": "integer"}, "weeks": {"type": "integer"}, "months": {"type": "integer"},
                "business": {"type": "boolean", "description": "add: skip Sat/Sun when adding days"},
                "from_tz": {"type": "string"}, "to_tz": {"type": "string"},
            },
            "required": ["action"],
        },
    },
}


def _d(s):
    return date.today() if not s else datetime.strptime(s.strip()[:10], "%Y-%m-%d").date()


def _fmt(d):
    return f"{d.isoformat()} ({d.strftime('%A')})"


def _add_months(d, n):
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    dim = [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return date(y, m, min(d.day, dim))


def _bdays(a, b):
    """Business days from a (exclusive) to b (inclusive); negative if b < a."""
    sign = 1 if b >= a else -1
    lo, hi = (a, b) if sign > 0 else (b, a)
    n, d = 0, lo
    while d < hi:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return sign * n


def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    n = h + l - 7 * m + 114
    return date(y, n // 31, n % 31 + 1)


def _holidays(y, region="ch"):
    """{date: name}. Fixed/Easter-based; regional extras are the common ones, not every canton's."""
    e = _easter(y)
    h = {date(y, 1, 1): "New Year", e - timedelta(days=2): "Good Friday", e + timedelta(days=1): "Easter Monday",
         e + timedelta(days=39): "Ascension", e + timedelta(days=50): "Whit Monday",
         date(y, 8, 1): "Swiss National Day", date(y, 12, 25): "Christmas"}
    if region in ("uk", "de", "nsw"):
        return _foreign_holidays(y, region, e)
    return h


def _nth_wd(y, m, wd, n):
    """n-th weekday (0=Mon) of a month; n=-1 means the last one."""
    if n > 0:
        d = date(y, m, 1)
        return d + timedelta(days=(wd - d.weekday()) % 7 + 7 * (n - 1))
    d = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() - wd) % 7)


def _sub(h, d, name, other=None):
    """Bank-holiday substitution: a weekend date moves to the next free Monday-Friday day."""
    while d.weekday() >= 5 or d in h:
        d += timedelta(days=1)
    h[d] = name + (" (substitute)" if other and d != other else "")


def _foreign_holidays(y, region, e):
    gf, em = e - timedelta(days=2), e + timedelta(days=1)
    h = {}
    if region == "de":
        h = {date(y, 1, 1): "New Year", gf: "Good Friday", em: "Easter Monday", date(y, 5, 1): "Labour Day",
             e + timedelta(days=39): "Ascension", e + timedelta(days=50): "Whit Monday",
             date(y, 10, 3): "German Unity Day", date(y, 12, 25): "Christmas", date(y, 12, 26): "Boxing Day"}
        return h
    h.update({gf: "Good Friday", em: "Easter Monday"})
    xmas, box = date(y, 12, 25), date(y, 12, 26)
    h[xmas] = "Christmas"
    h[box] = "Boxing Day"
    if xmas.weekday() >= 5:
        del h[xmas]
        _sub(h, xmas, "Christmas", xmas)
    if box.weekday() >= 5 or box in h:
        h.pop(box, None)
        _sub(h, box, "Boxing Day", box)
    ny = date(y, 1, 1)
    if region == "uk":
        h.update({_nth_wd(y, 5, 0, 1): "Early May", _nth_wd(y, 5, 0, -1): "Spring bank holiday",
                  _nth_wd(y, 8, 0, -1): "Summer bank holiday"})
    else:
        h.update({e - timedelta(days=1): "Easter Saturday", e: "Easter Sunday", date(y, 4, 25): "Anzac Day",
                  _nth_wd(y, 6, 0, 2): "King's Birthday", _nth_wd(y, 10, 0, 1): "Labour Day"})
        _sub(h, date(y, 1, 26), "Australia Day", date(y, 1, 26))
    if ny.weekday() >= 5:
        _sub(h, ny, "New Year", ny)
    else:
        h[ny] = "New Year"
    return h


_WD = {n: i for i, n in enumerate(["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])}
_WD.update({k[:3]: v for k, v in list(_WD.items())})
_MO = {n: i + 1 for i, n in enumerate(["january", "february", "march", "april", "may", "june", "july",
                                       "august", "september", "october", "november", "december"])}
_MO.update({k[:3]: v for k, v in list(_MO.items())})
_UNIT = {"day": "days", "week": "weeks", "month": "months", "year": "years"}


def _shift(d, n, unit):
    if unit == "days":
        return d + timedelta(days=n)
    if unit == "weeks":
        return d + timedelta(weeks=n)
    return _add_months(d, n * (12 if unit == "years" else 1))


def _parse(text, base):
    """English relative phrase -> date; ValueError if not understood."""
    import re
    t = re.sub(r"\s+", " ", text.lower().strip())
    if t in ("today", "now"):
        return base
    if t == "tomorrow":
        return base + timedelta(days=1)
    if t == "yesterday":
        return base - timedelta(days=1)
    m = re.fullmatch(r"in (\d+) (day|week|month|year)s?", t)
    if m:
        return _shift(base, int(m[1]), _UNIT[m[2]])
    m = re.fullmatch(r"(\d+) (day|week|month|year)s? (ago|from now)", t)
    if m:
        return _shift(base, int(m[1]) * (-1 if m[3] == "ago" else 1), _UNIT[m[2]])
    m = re.fullmatch(r"(next|last|this) (day|week|month|year)", t)
    if m:
        return _shift(base, {"next": 1, "last": -1, "this": 0}[m[1]], _UNIT[m[2]])
    m = re.fullmatch(r"(end|start|beginning) of (?:the |this |next )?(week|month|year)(?: (.*))?", t)
    if m:
        nxt = " next " in f" {t} " and 1 or 0
        if m[2] == "month":
            f = _add_months(base.replace(day=1), nxt)
            return f if m[1] != "end" else _add_months(f, 1) - timedelta(days=1)
        if m[2] == "year":
            y = base.year + nxt
            return date(y, 1, 1) if m[1] != "end" else date(y, 12, 31)
        mon = base - timedelta(days=base.weekday()) + timedelta(weeks=nxt)
        return mon if m[1] != "end" else mon + timedelta(days=4)
    m = re.fullmatch(r"(next|last|this)? ?([a-z]+)", t)
    if m and m[2] in _WD:
        wd = _WD[m[2]]
        delta = (wd - base.weekday()) % 7
        if m[1] == "next":
            return base + timedelta(days=delta or 7)
        if m[1] == "last":
            return base - timedelta(days=(base.weekday() - wd) % 7 or 7)
        return base + timedelta(days=delta)
    m = re.fullmatch(r"(first|second|third|fourth|last) ([a-z]+) (?:of|in) ([a-z]+)(?: (\d{4}))?", t)
    if m and m[2] in _WD and m[3] in _MO:
        mo, wd = _MO[m[3]], _WD[m[2]]
        y = int(m[4]) if m[4] else base.year + (1 if (mo, 1) < (base.month, 1) else 0)
        if m[1] == "last":
            d = _add_months(date(y, mo, 1), 1) - timedelta(days=1)
            return d - timedelta(days=(d.weekday() - wd) % 7)
        d = date(y, mo, 1)
        d += timedelta(days=(wd - d.weekday()) % 7 + 7 * ["first", "second", "third", "fourth"].index(m[1]))
        return d
    raise ValueError(f"cannot parse {text!r}")


def run(arguments):
    a = arguments or {}
    act = a.get("action", "info")
    try:
        if act == "info":
            d = _d(a.get("date"))
            iso = d.isocalendar()
            return (f"{_fmt(d)}; ISO week {iso[0]}-W{iso[1]:02d}; day {d.timetuple().tm_yday} of year; "
                    f"{(d - date.today()).days:+d} days from today ({_fmt(date.today())})")
        if act == "add":
            d = _d(a.get("date"))
            d = _add_months(d, int(a.get("months") or 0))
            n = int(a.get("days") or 0) + 7 * int(a.get("weeks") or 0)
            if a.get("business"):
                step = 1 if n >= 0 else -1
                left = abs(n)
                while left:
                    d += timedelta(days=step)
                    if d.weekday() < 5:
                        left -= 1
            else:
                d += timedelta(days=n)
            return _fmt(d)
        if act == "parse":
            base = _d(a.get("date"))
            return f"{_fmt(_parse(a['text'], base))} (base {_fmt(base)})"
        if act == "holidays":
            y = int(a.get("year") or date.today().year)
            reg = a.get("region") or "ch"
            return "\n".join(f"{_fmt(d)} {n}" for d, n in sorted(_holidays(y, reg).items()))
        if act == "diff":
            x, y = _d(a.get("date")), _d(a.get("to"))
            n = (y - x).days
            reg = a.get("region")
            bd, note = _bdays(x, y), "Mon-Fri, no holidays"
            if reg:
                lo, hi = min(x, y), max(x, y)
                hol = {d for yr in range(lo.year, hi.year + 1) for d in _holidays(yr, reg) if lo < d <= hi and d.weekday() < 5}
                bd -= (1 if y >= x else -1) * len(hol)
                note = f"Mon-Fri minus {len(hol)} {reg} holidays"
            return f"{_fmt(x)} -> {_fmt(y)}: {n} days ({n // 7} weeks {abs(n) % 7 if n >= 0 else n % 7} days), {bd} business days ({note})"
        if act == "convert":
            s = (a.get("date") or datetime.now().strftime("%Y-%m-%d %H:%M")).strip()
            dt = datetime.strptime(s[:16].replace("T", " "), "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(a["from_tz"]))
            out = dt.astimezone(ZoneInfo(a["to_tz"]))
            return f"{dt:%Y-%m-%d %H:%M %a %Z (UTC%z)} = {out:%Y-%m-%d %H:%M %a %Z (UTC%z)}"
        return f"error: unknown action {act!r}"
    except KeyError as e:
        return f"error: missing {e}"
    except Exception as e:
        return f"error: {type(e).__name__}: {e}"
