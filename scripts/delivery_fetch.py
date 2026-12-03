"""NSE ki roz ki 'sec_bhavdata_full' file se delivery data (delivery qty / delivery %) Nifty 1000 ke liye.
Output: data/delivery/delivery.json  {"asof","days":[...20 din...],"keys":["per","dq","tq"],"s":{SYM:[[per,dq,tq] ya null, har din ke liye]}}
Sirf public data (NSE), koi secret nahi. Chalta rahe: har run mein jo din baaki hain wahi laata hai (idempotent). Sirf jaankari, buy/sell salah nahi."""
import csv, datetime as dt, io, json, os, sys, time, urllib.request, urllib.error

KEEP = 20            # kitne trading din rakhne hain
LOOKBACK = 40        # kitne calendar din peeche tak dhundhna hai
OUT = "data/delivery/delivery.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_%s.csv"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def num(x):
    try:
        return float(str(x).strip().replace(",", ""))
    except Exception:
        return None


def parse(text, universe):
    """CSV text -> {SYM: [per, dq, tq]} (sirf EQ / BE series, universe ke symbol). Date file se bhi (DATE1) nikalta hai."""
    rd = csv.reader(io.StringIO(text))
    hdr = [h.strip().upper() for h in next(rd)]
    ix = {h: i for i, h in enumerate(hdr)}
    need = ["SYMBOL", "SERIES", "DATE1", "TTL_TRD_QNTY", "DELIV_QTY", "DELIV_PER"]
    if any(k not in ix for k in need):
        raise ValueError("header badla: " + ",".join(hdr))
    out, day = {}, None
    for r in rd:
        if len(r) < len(hdr):
            continue
        sym, ser = r[ix["SYMBOL"]].strip(), r[ix["SERIES"]].strip()
        if ser not in ("EQ", "BE") or sym not in universe:
            continue
        per, dq, tq = num(r[ix["DELIV_PER"]]), num(r[ix["DELIV_QTY"]]), num(r[ix["TTL_TRD_QNTY"]])
        if per is None or tq is None:
            continue
        out[sym] = [round(per, 2), int(dq or 0), int(tq)]
        if day is None:
            try:
                day = dt.datetime.strptime(r[ix["DATE1"]].strip(), "%d-%b-%Y").date().isoformat()
            except Exception:
                pass
    return day, out


def fetch(d):
    req = urllib.request.Request(URL % d.strftime("%d%m%Y"), headers={"User-Agent": UA, "Referer": "https://www.nseindia.com/"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read().decode("utf-8", "replace")
        return t if t.count("\n") > 500 else None     # chhoti file = holiday / adhuri
    except urllib.error.HTTPError as e:
        if e.code != 404:
            print("  HTTP", e.code, d)
        return None
    except Exception as e:
        print("  fail", d, e)
        return None


def main():
    uni = {x[0] for x in json.load(open("data/nifty1000/n1000.json", encoding="utf-8"))["list"]}
    old = {}
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding="utf-8"))
        except Exception:
            old = {}
    have = {}                       # din -> {sym: [per,dq,tq]}
    for i, day in enumerate(old.get("days", [])):
        for s, v in old.get("s", {}).items():
            if i < len(v) and v[i]:
                have.setdefault(day, {})[s] = v[i]
        have.setdefault(day, {})
    today = dt.datetime.now(IST).date()
    got = 0
    for k in range(LOOKBACK):
        d = today - dt.timedelta(days=k)
        if d.weekday() >= 5 or d.isoformat() in have:
            continue
        if len(have) >= KEEP and d.isoformat() < min(have):
            break
        t = fetch(d)
        time.sleep(1.0)
        if not t:
            continue
        try:
            day, rows = parse(t, uni)
        except Exception as e:
            print("parse fail", d, e); continue
        if day and len(rows) > 300:
            have[day] = rows; got += 1; print("ok", day, len(rows))
    if not have:
        print("koi din nahi mila"); sys.exit(1)
    days = sorted(have)[-KEEP:]
    syms = sorted({s for d in days for s in have[d]})
    s = {x: [have[d].get(x) for d in days] for x in syms}
    j = {"asof": days[-1], "days": days, "keys": ["per", "dq", "tq"], "n": len(syms), "s": s,
         "updated": dt.datetime.now(IST).isoformat(timespec="minutes")}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(j, fh, separators=(",", ":"))
    print("delivery:", len(syms), "stock,", len(days), "din, asof", days[-1], "(naye din:", got, ")")


if __name__ == "__main__":
    main()
