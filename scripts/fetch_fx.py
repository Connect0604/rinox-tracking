#!/usr/bin/env python3
"""Write fx.json: today's USD->INR reference rate plus the previous day's, so
the header badge can show whether the rupee moved up or down.

Source is the same one the badge already used (open.er-api.com). It only
returns the latest rate, so the previous one is carried over from the file
written on the earlier day: when the API's date changes, the old rate becomes
`prevRate`. Refuses to overwrite on a bad response.
"""
import json, os, sys, urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

URL = os.environ.get("FX_URL", "https://open.er-api.com/v6/latest/USD")
OUT = sys.argv[1] if len(sys.argv) > 1 else "fx.json"
LO, HI = 30, 200   # sanity band for INR per USD

def main():
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (rinox-tracking fx updater)"})
        d = json.load(urllib.request.urlopen(req, timeout=30))
        rate = float(d["rates"]["INR"])
        if d.get("result") != "success" or not (LO <= rate <= HI): raise ValueError("bad response: %r" % rate)
        as_of = parsedate_to_datetime(d["time_last_update_utc"]).astimezone(timezone.utc).date().isoformat()
    except Exception as e:
        print("FAILED:", e, file=sys.stderr); return 1

    old = {}
    try: old = json.load(open(OUT))
    except Exception: pass

    out = {"rate": rate, "asOf": as_of, "base": "USD", "quote": "INR", "source": "open.er-api.com"}
    if old.get("asOf") and old["asOf"] != as_of and isinstance(old.get("rate"), (int, float)):
        out["prevRate"], out["prevAsOf"] = old["rate"], old["asOf"]          # a new day: yesterday's rate moves to prev
    elif old.get("asOf") == as_of and "prevRate" in old:
        out["prevRate"], out["prevAsOf"] = old["prevRate"], old["prevAsOf"]  # same day: keep the existing prev
    with open(OUT, "w") as f: json.dump(out, f, indent=1); f.write("\n")
    print("OK", out); return 0

if __name__ == "__main__":
    sys.exit(main())
