#!/usr/bin/env python3
"""Fetch the latest LME Nickel Cash (Official Settlement) price, in USD/MT,
from Westmetall's public table and write it to nickel.json.

Fails loudly (non-zero exit, file untouched) if the page can't be read or
doesn't look like a nickel price, so a layout change never publishes junk.
"""
import json, re, sys, urllib.request
from datetime import datetime
from html import unescape

URLS = [
    "https://www.westmetall.com/en/markdaten.php?action=table&field=LME_Ni_cash",
    "https://www.westmetall.com/en/markdaten.php",
]
OUT = sys.argv[1] if len(sys.argv) > 1 else "nickel.json"
# Sanity band for nickel, USD/MT. Outside this we refuse to publish.
LO, HI = 5000, 60000

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (rinox-tracking price updater)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")

def parse_date(s):
    s = s.strip().rstrip(".")
    for f in ("%d. %B %Y", "%d %B %Y", "%d.%m.%Y", "%Y-%m-%d", "%d. %b %Y", "%d %b %Y"):
        try: return datetime.strptime(s, f).date()
        except ValueError: pass
    return None

def parse_num(s):
    s = s.strip().replace("\xa0", "")
    if re.fullmatch(r"\d{1,3}(,\d{3})*(\.\d+)?", s): return float(s.replace(",", ""))
    if re.fullmatch(r"\d{1,3}(\.\d{3})*(,\d+)?", s): return float(s.replace(".", "").replace(",", "."))
    if re.fullmatch(r"\d+(\.\d+)?", s): return float(s)
    return None

def rows(html):
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S | re.I):
        cells = [unescape(re.sub(r"<[^>]+>", "", c)).strip()
                 for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
        if cells: yield cells

def latest_from_table(html):
    """Two newest (date, price) rows, newest first, from a table whose rows
    are: date | cash | ...  Returns [] if none found."""
    found = {}
    for cells in rows(html):
        d = parse_date(cells[0])
        if not d or len(cells) < 2: continue
        v = parse_num(cells[1])
        if v is None or not (LO <= v <= HI): continue
        found[d] = v
    return sorted(found.items(), reverse=True)[:2]

def main():
    last_err = None
    for url in URLS:
        try:
            top = latest_from_table(get(url))
            if top:
                d, v = top[0]
                out = {"price": v, "asOf": d.isoformat(), "unit": "USD/MT",
                       "source": "LME Nickel Cash Official Settlement (via Westmetall)"}
                if len(top) > 1:   # previous trading day, for the up/down arrow
                    out["prevPrice"] = top[1][1]
                    out["prevAsOf"] = top[1][0].isoformat()
                with open(OUT, "w") as f: json.dump(out, f, indent=1); f.write("\n")
                print("OK", out); return 0
            last_err = "no nickel row found at " + url
        except Exception as e:
            last_err = "%s: %s" % (url, e)
    print("FAILED:", last_err, file=sys.stderr); return 1

if __name__ == "__main__":
    sys.exit(main())
