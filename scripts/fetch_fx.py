#!/usr/bin/env python3
"""Write fx.json: the USD->INR reference rate plus the previous trading day's,
so the header badge can show whether the rupee moved up or down.

Sources, tried in order (the first that yields a sane rate wins):
  1. FBIL  - India's official reference rate, via Frankfurter (has history)
  2. ECB   - ECB reference rate, via Frankfurter (has history)
  3. open.er-api.com - the badge's original source (latest only, no history)

1 and 2 return a date range, so the previous day comes straight from the same
source. 3 returns only the latest rate, so its previous day is carried over
from the last file *only if that file came from the same source* - never a
change computed across two different sources.

Every attempt is logged, so the GitHub Actions log shows which source was used
and why the others were skipped. On total failure the old file is left alone.
"""
import json, os, sys, urllib.request
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

OUT = sys.argv[1] if len(sys.argv) > 1 else "fx.json"
LO, HI = 30, 200   # sanity band for INR per USD
MAX_AGE_DAYS = 4   # skip a source whose newest rate is older than this (a long weekend + a holiday)
FRANK = "https://api.frankfurter.dev"

def candidates(frm, to):
    q = "base=USD&quotes=INR"
    return [
        ("FBIL (Frankfurter v2, providers=)",  "FBIL", "%s/v2/rates?%s&providers=FBIL&from=%s&to=%s" % (FRANK, q, frm, to)),
        ("FBIL (Frankfurter v2, provider=)",   "FBIL", "%s/v2/rates?%s&provider=FBIL&from=%s&to=%s" % (FRANK, q, frm, to)),
        ("FBIL (Frankfurter v2, /providers/)", "FBIL", "%s/v2/providers/fbil/rates?%s&from=%s&to=%s" % (FRANK, q, frm, to)),
        ("ECB (Frankfurter v1 range)",         "ECB",  "%s/v1/%s..%s?base=USD&symbols=INR" % (FRANK, frm, to)),
        ("ECB (Frankfurter v2, providers=)",   "ECB",  "%s/v2/rates?%s&providers=ECB&from=%s&to=%s" % (FRANK, q, frm, to)),
    ]

def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (rinox-tracking fx updater)"})
    return json.load(urllib.request.urlopen(req, timeout=30))

def to_rate(x):
    """INR per USD as a float, or None. A value below 1 is read as the inverse quote."""
    try: x = float(x)
    except (TypeError, ValueError): return None
    if 0 < x < 1: x = 1 / x
    return x if LO <= x <= HI else None

def parse_series(j):
    """-> ({iso_date: rate}, provider_names_seen). Accepts the response shapes
    Frankfurter has used: {rates:{date:{INR:x}}}, {rates:[{date,rate,..}]},
    a bare list of {date,rate,..}, or a single {date, rates:{INR:x}}."""
    out, provs = {}, set()
    def add(d, v, prov=None, quote="INR"):
        if quote not in (None, "INR"): return
        r = to_rate(v)
        if d and r is not None: out[str(d)[:10]] = r
        if prov: provs.add(str(prov).upper())
    rows = j if isinstance(j, list) else None
    if rows is None and isinstance(j, dict):
        rt = j.get("rates")
        if isinstance(rt, list): rows = rt
        elif isinstance(rt, dict):
            for d, v in rt.items():
                if isinstance(v, dict): add(d, v.get("INR"), v.get("provider"))
                elif j.get("date") and d == "INR": add(j["date"], v, j.get("provider"))
        elif "rate" in j: add(j.get("date"), j.get("rate"), j.get("provider"), j.get("quote", "INR"))
    for r in rows or []:
        if isinstance(r, dict):
            add(r.get("date"), r.get("rate", (r.get("rates") or {}).get("INR")), r.get("provider"), r.get("quote", "INR"))
    return out, provs

def from_frankfurter(today):
    frm, to = (today - timedelta(days=12)).isoformat(), today.isoformat()
    for label, want, url in candidates(frm, to):
        try:
            series, provs = parse_series(get_json(url))
        except Exception as e:
            print("  skip %-36s %s" % (label, e)); continue
        if provs and want not in provs:
            print("  skip %-36s returned provider %s, wanted %s" % (label, sorted(provs), want)); continue
        if not series:
            print("  skip %-36s no usable INR rates in reply" % label); continue
        days = sorted(series)
        age = (today - date.fromisoformat(days[-1])).days
        if age > MAX_AGE_DAYS:
            print("  skip %-36s newest rate is %s, %d days old (limit %d)" % (label, days[-1], age, MAX_AGE_DAYS)); continue
        print("  USE  %-36s %d day(s), latest %s = %s" % (label, len(days), days[-1], series[days[-1]]))
        out = {"rate": series[days[-1]], "asOf": days[-1], "source": want}
        if len(days) > 1: out["prevRate"], out["prevAsOf"] = series[days[-2]], days[-2]
        return out
    return None

def from_er_api():
    d = get_json("https://open.er-api.com/v6/latest/USD")
    rate = to_rate(d["rates"]["INR"])
    if d.get("result") != "success" or rate is None: raise ValueError("bad response")
    as_of = parsedate_to_datetime(d["time_last_update_utc"]).astimezone(timezone.utc).date().isoformat()
    print("  USE  open.er-api.com (latest only)  %s = %s" % (as_of, rate))
    return {"rate": rate, "asOf": as_of, "source": "open.er-api.com"}

def build(today, old):
    out = None
    try: out = from_frankfurter(today)
    except Exception as e: print("  Frankfurter failed:", e)
    if out is None:
        try: out = from_er_api()
        except Exception as e: print("  er-api failed:", e); return None
        if out["source"] == old.get("source") and "prevRate" not in out:     # latest-only source: carry history over
            if old.get("asOf") != out["asOf"] and isinstance(old.get("rate"), (int, float)):
                out["prevRate"], out["prevAsOf"] = old["rate"], old["asOf"]
            elif old.get("asOf") == out["asOf"] and "prevRate" in old:
                out["prevRate"], out["prevAsOf"] = old["prevRate"], old["prevAsOf"]
    out.update({"base": "USD", "quote": "INR"})
    return out

def main():
    old = {}
    try: old = json.load(open(OUT))
    except Exception: pass
    out = build(datetime.now(timezone.utc).date(), old)
    if out is None: print("FAILED: no source gave a usable rate", file=sys.stderr); return 1
    with open(OUT, "w") as f: json.dump(out, f, indent=1); f.write("\n")
    print("OK", out); return 0

if __name__ == "__main__":
    sys.exit(main())
