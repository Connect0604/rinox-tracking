#!/usr/bin/env python3
"""Write fx-official.json: the OFFICIAL USD->INR reference rate plus the previous
trading day's, for the "Official rate" view of the header currency badge.

Sources, tried in order (first one that is fresh and sane wins):
  1. FBIL - India's official reference rate, via Frankfurter
  2. ECB  - ECB reference rate, via Frankfurter

Both return a date range, so the previous day comes from the same source.
A source whose newest rate is more than MAX_AGE_DAYS old is skipped (FBIL's
feed has been seen lagging by a week). If neither is usable the old file is
left alone and the job exits non-zero. Every attempt is logged.
"""
import json, sys, urllib.request
from datetime import date, datetime, timedelta, timezone

OUT = sys.argv[1] if len(sys.argv) > 1 else "fx-official.json"
LO, HI = 30, 200      # sanity band for INR per USD
MAX_AGE_DAYS = 4      # a long weekend plus a holiday
FRANK = "https://api.frankfurter.dev"

def candidates(frm, to):
    return [
        ("FBIL (Frankfurter v2)", "FBIL", "%s/v2/rates?base=USD&quotes=INR&providers=FBIL&from=%s&to=%s" % (FRANK, frm, to)),
        ("ECB (Frankfurter v1)",  "ECB",  "%s/v1/%s..%s?base=USD&symbols=INR" % (FRANK, frm, to)),
        ("ECB (Frankfurter v2)",  "ECB",  "%s/v2/rates?base=USD&quotes=INR&providers=ECB&from=%s&to=%s" % (FRANK, frm, to)),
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
    """-> ({iso_date: rate}, provider_names_seen). Accepts {rates:{date:{INR:x}}},
    {rates:[rows]}, a bare list of rows, or a single {date, rates:{INR:x}}."""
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

def build(today):
    frm, to = (today - timedelta(days=12)).isoformat(), today.isoformat()
    for label, want, url in candidates(frm, to):
        try:
            series, provs = parse_series(get_json(url))
        except Exception as e:
            print("  skip %-24s %s" % (label, e)); continue
        if provs and want not in provs:
            print("  skip %-24s returned provider %s, wanted %s" % (label, sorted(provs), want)); continue
        if not series:
            print("  skip %-24s no usable INR rates in reply" % label); continue
        days = sorted(series)
        age = (today - date.fromisoformat(days[-1])).days
        if age > MAX_AGE_DAYS:
            print("  skip %-24s newest rate is %s, %d days old (limit %d)" % (label, days[-1], age, MAX_AGE_DAYS)); continue
        print("  USE  %-24s %d day(s), latest %s = %s" % (label, len(days), days[-1], series[days[-1]]))
        out = {"rate": series[days[-1]], "asOf": days[-1], "source": want, "base": "USD", "quote": "INR"}
        if len(days) > 1: out["prevRate"], out["prevAsOf"] = series[days[-2]], days[-2]
        return out
    return None

def main():
    out = build(datetime.now(timezone.utc).date())
    if out is None: print("FAILED: no official source gave a fresh, usable rate", file=sys.stderr); return 1
    with open(OUT, "w") as f: json.dump(out, f, indent=1); f.write("\n")
    print("OK", out); return 0

if __name__ == "__main__":
    sys.exit(main())
