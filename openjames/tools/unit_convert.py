"""unit_convert: exact unit conversion (length, mass, volume, area, speed, temperature, data, time). No FX (needs a rate source)."""

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "unit_convert",
        "description": (
            "Convert `value` from unit `from` to unit `to` exactly (offline). Dimensions: length (mm cm m km in ft yd mi nmi), "
            "mass (mg g kg t oz lb st), volume (ml l tsp tbsp floz cup pt qt gal(US)), area (m2 km2 ha ft2 acre), "
            "speed (m/s km/h mph kn), temperature (c f k), data (b kb mb gb tb kib mib gib), time (s min h d wk). "
            "Not currencies."),
        "parameters": {
            "type": "object",
            "properties": {
                "value": {"type": "number"},
                "from": {"type": "string"},
                "to": {"type": "string"},
            },
            "required": ["value", "from", "to"],
        },
    },
}

_D = {
    "length": {"mm": .001, "cm": .01, "m": 1, "km": 1000, "in": .0254, "ft": .3048, "yd": .9144, "mi": 1609.344, "nmi": 1852},
    "mass": {"mg": 1e-6, "g": .001, "kg": 1, "t": 1000, "oz": .028349523125, "lb": .45359237, "st": 6.35029318},
    "volume": {"ml": .001, "l": 1, "tsp": .00492892159375, "tbsp": .01478676478125, "floz": .0295735295625,
               "cup": .2365882365, "pt": .473176473, "qt": .946352946, "gal": 3.785411784},
    "area": {"m2": 1, "km2": 1e6, "ha": 1e4, "ft2": .09290304, "acre": 4046.8564224},
    "speed": {"m/s": 1, "km/h": 1 / 3.6, "mph": .44704, "kn": 1852 / 3600},
    "data": {"b": 1, "kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12, "kib": 1024, "mib": 1024**2, "gib": 1024**3},
    "time": {"s": 1, "min": 60, "h": 3600, "d": 86400, "wk": 604800},
}
_ALIAS = {"meter": "m", "metre": "m", "kilometer": "km", "inch": "in", "inches": "in", "foot": "ft", "feet": "ft",
          "mile": "mi", "miles": "mi", "pound": "lb", "pounds": "lb", "lbs": "lb", "ounce": "oz", "liter": "l", "litre": "l",
          "gallon": "gal", "°c": "c", "°f": "f", "celsius": "c", "fahrenheit": "f", "kelvin": "k", "km/hr": "km/h",
          "kph": "km/h", "knot": "kn", "knots": "kn", "sec": "s", "hr": "h", "day": "d", "week": "wk", "gram": "g",
          "kilogram": "kg", "kilo": "kg", "m^2": "m2", "sqm": "m2", "sqft": "ft2", "hectare": "ha"}
_TEMP = {"c", "f", "k"}


def _norm(u):
    u = str(u).strip().lower()
    return _ALIAS.get(u, u)


def _dim(u):
    if u in _TEMP:
        return "temperature"
    for d, t in _D.items():
        if u in t:
            return d
    return None


def run(arguments: dict):
    v = arguments.get("value")
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return "error: value (number) is required"
    a, b = _norm(arguments.get("from", "")), _norm(arguments.get("to", ""))
    da, db = _dim(a), _dim(b)
    if not da or not db:
        return f"error: unknown unit: {a if not da else b}"
    if da != db:
        return f"error: incompatible: {a} is {da}, {b} is {db}"
    if da == "temperature":
        k = {"c": v + 273.15, "f": (v - 32) * 5 / 9 + 273.15, "k": v}[a]
        r = {"c": k - 273.15, "f": (k - 273.15) * 9 / 5 + 32, "k": k}[b]
    else:
        r = v * _D[da][a] / _D[da][b]
    return f"{v:g} {a} = {r:.6g} {b} ({da})"
