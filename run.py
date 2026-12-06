#!/usr/bin/env python3
"""Market Scanner - Etap 1 (Free). Pobiera dane, ocenia sygnaly regulowo, zapisuje JSON.
Brak zaleznosci zewnetrznych. Nie zmyslamy danych: blad zrodla = status 'niedostepne'."""
import csv, io, json, os, re, hashlib, time, email.utils
import datetime as dt, urllib.request, urllib.parse
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "data")
NOW = dt.datetime.now(dt.timezone.utc)
SEC_UA = os.environ.get("SEC_USER_AGENT") or "MarketScanner admin@example.com"
HORIZONS = {"1d": 1, "3d": 3, "7d": 7, "30d": 30}

# (id, regex, instrumenty, kierunek, sila bazowa, kategoria)
RULES = [
 ("tariff", r"\btariffs?\b|\bcła\b", ["NASDAQ 100"], "SHORT", 5, "Polityka handlowa"),
 ("ratecut", r"rate cuts?|cuts? (interest )?rates|dovish", ["NASDAQ 100"], "LONG", 5, "Polityka monetarna"),
 ("ratehike", r"rate hikes?|raises? rates|hawkish", ["NASDAQ 100"], "SHORT", 5, "Polityka monetarna"),
 ("mideast", r"\bIran\b|Hormuz|missile|airstrike", ["WTI", "Gold"], "LONG", 5, "Geopolityka"),
 ("export", r"export controls?|chip ban|semiconductor restrictions?", ["NASDAQ 100"], "SHORT", 6, "Eksport technologii"),
 ("sanctions", r"\bsanctions?\b", ["WTI"], "LONG", 4, "Sankcje"),
 ("ceasefire", r"cease-?fire|peace deal", ["WTI"], "SHORT", 4, "Geopolityka"),
]
TICKER_RULES = [
 ("t_pos", r"beats? (estimates|expectations)|raises? (guidance|outlook)|record revenue", "LONG", "Wyniki / prognozy"),
 ("t_neg", r"misses? (estimates|expectations)|cuts? (guidance|outlook)|plunges?|lawsuit|investigation|recall", "SHORT", "Ryzyko spolki"),
]

def load(path, default):
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except Exception: return default

def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, indent=1)

def fetch(url, ua="Mozilla/5.0 MarketScanner", retries=3):
    err = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=20) as f: return f.read().decode("utf-8", "replace")
        except Exception as e:
            err = e; time.sleep(2 * (i + 1))
    raise err

def parse_date(s):
    if not s: return None
    try: d = email.utils.parsedate_to_datetime(s)
    except Exception:
        try: d = dt.datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
        except Exception: return None
    if d.tzinfo is None: d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone(dt.timezone.utc).isoformat(timespec="minutes")

def parse_feed(xml):
    out = []
    for el in ET.fromstring(xml).iter():
        if el.tag.split("}")[-1] not in ("item", "entry"): continue
        d = {c.tag.split("}")[-1]: c for c in el}
        title = re.sub(r"\s+", " ", (d["title"].text or "")).strip() if "title" in d else ""
        link = (d["link"].get("href") or (d["link"].text or "")).strip() if "link" in d else ""
        when = next((d[k].text for k in ("pubDate", "updated", "published") if k in d and d[k].text), "")
        if title: out.append({"title": title, "link": link, "time": parse_date(when)})
    return out

def fetch_price(sym):
    txt = fetch("https://stooq.com/q/d/l/?s=%s&i=d" % urllib.parse.quote(sym))
    rows = [r for r in csv.DictReader(io.StringIO(txt)) if r.get("Close")]
    if len(rows) < 2: raise ValueError("brak danych")
    c, p = float(rows[-1]["Close"]), float(rows[-2]["Close"])
    return {"price": c, "prev": p, "change_pct": round((c / p - 1) * 100, 2), "date": rows[-1]["Date"]}

def collect_prices(cfg):
    prices, status = {}, []
    names = {n: v["symbol"] for n, v in cfg["instruments"].items()}
    kinds = {n: v["kind"] for n, v in cfg["instruments"].items()}
    for t in cfg["watchlist"]:
        names[t] = t.lower() + ".us"; kinds[t] = "akcja"
    for n, sym in names.items():
        try:
            prices[n] = dict(fetch_price(sym), kind=kinds[n], note="dzienne zamkniecie (Stooq), dane opoznione")
        except Exception as e:
            status.append({"name": n, "error": str(e)[:120]})
    return prices, status

def collect_feeds(cfg):
    items, src = [], []
    for f in cfg["feeds"]:
        s = {"name": f["name"], "grade": f["grade"], "checked": NOW.isoformat(timespec="minutes")}
        try:
            got = parse_feed(fetch(f["url"]))
            for g in got: g.update(source=f["name"], grade=f["grade"])
            items += got; s.update(status="aktywne", items=len(got))
        except Exception as e:
            s.update(status="niedostepne", error=str(e)[:120], items=0)
        src.append(s)
    for t in cfg["watchlist"]:
        s = {"name": "SEC EDGAR " + t, "grade": "A", "checked": NOW.isoformat(timespec="minutes")}
        try:
            url = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=%s&type=&dateb=&owner=include&count=15&output=atom" % t
            got = [g for g in parse_feed(fetch(url, ua=SEC_UA)) if re.match(r"(4|8-K|13D|13G|SC 13)", g["title"])]
            for g in got: g.update(source=s["name"], grade="A", ticker=t, kind="filing")
            items += got; s.update(status="aktywne", items=len(got))
        except Exception as e:
            s.update(status="niedostepne", error=str(e)[:120], items=0)
        src.append(s); time.sleep(0.4)
    return items, src

def make_signals(items, prices, cfg):
    """Laczy powiazane doniesienia w jeden katalizator. Zrodla C/D nie tworza sygnalow."""
    clusters = {}
    tickers = cfg["watchlist"]
    for it in items:
        if it["grade"] not in ("A", "B") or not it.get("time") or it.get("kind") == "filing": continue
        age = (NOW - dt.datetime.fromisoformat(it["time"])).total_seconds() / 3600
        if age > 48: continue
        hits = [(r[0], r[2], r[3], r[4], r[5]) for r in RULES if re.search(r[1], it["title"], re.I)]
        for t in tickers:
            if re.search(r"\b%s\b" % t, it["title"]):
                for r in TICKER_RULES:
                    if re.search(r[1], it["title"], re.I): hits.append((r[0] + "_" + t, [t], r[2], 5, r[3]))
        for rid, insts, direction, base, cat in hits:
            key = hashlib.sha1(("%s|%s" % (rid, it["time"][:10])).encode()).hexdigest()[:12]
            c = clusters.setdefault(key, {"id": key, "rule": rid, "category": cat, "instruments": insts,
                "direction": direction, "base": base, "sources": []})
            if not any(s["link"] == it["link"] for s in c["sources"]):
                c["sources"].append({"name": it["source"], "grade": it["grade"], "title": it["title"],
                                     "link": it["link"], "time": it["time"]})
    sigs = []
    for c in clusters.values():
        names = {s["name"] for s in c["sources"]}
        hasA = any(s["grade"] == "A" for s in c["sources"])
        c["strength"] = min(8, c["base"] + (1 if hasA else 0) + (1 if len(names) >= 2 else 0))
        c["confidence"] = "wysoki" if hasA and len(names) >= 2 else ("sredni" if hasA or len(names) >= 2 else "niski")
        c["event_time"] = min(s["time"] for s in c["sources"])
        c["created"] = NOW.isoformat(timespec="minutes")
        c["status"] = "nowy"
        c["horizon"] = "1-3 dni"
        c["method"] = "heurystyka slow kluczowych (bez analizy AI); kierunek niepewny"
        c["risks"] = "Informacja mogla byc juz wyceniona; naglowek moze nie oddawac tresci."
        c["price_at_signal"] = {i: prices[i]["price"] for i in c["instruments"] if i in prices}
        c["outcomes"] = {}
        sigs.append(c)
    return sigs

def update_history(hist, new, prices, cfg):
    for s in new:
        if s["id"] not in hist: hist[s["id"]] = s
        else:  # oryginal niezmienny, dopisujemy tylko pozniejsze zrodla
            h = hist[s["id"]]
            have = {x["link"] for x in h["sources"]} | {x["link"] for x in h.get("later_sources", [])}
            h.setdefault("later_sources", []).extend(x for x in s["sources"] if x["link"] not in have)
    for h in hist.values():
        age_h = (NOW - dt.datetime.fromisoformat(h["created"])).total_seconds() / 3600
        if h["status"] != "wygasly" and age_h > cfg["signal_expiry_hours"]: h["status"] = "wygasly"
        for inst, p0 in h.get("price_at_signal", {}).items():
            if inst not in prices or h["direction"] not in ("LONG", "SHORT"): continue
            for name, days in HORIZONS.items():
                key = inst + "@" + name
                if age_h >= days * 24 and key not in h["outcomes"]:
                    pct = round((prices[inst]["price"] / p0 - 1) * 100, 2)
                    ok = pct > 0 if h["direction"] == "LONG" else pct < 0
                    h["outcomes"][key] = {"pct": pct, "direction_ok": ok, "measured": NOW.isoformat(timespec="minutes")}
    return hist

def stats(hist):
    out = {}
    for h in hist.values():
        for k, o in h["outcomes"].items():
            hz = k.split("@")[1]; b = out.setdefault(hz, {"n": 0, "hits": 0})
            b["n"] += 1; b["hits"] += 1 if o["direction_ok"] else 0
    return out

def main():
    cfg = load(os.path.join(ROOT, "config.json"), None)
    prices, price_err = collect_prices(cfg)
    items, src = collect_feeds(cfg)
    hist = load(os.path.join(DATA, "signals.json"), {})
    hist = update_history(hist, make_signals(items, prices, cfg), prices, cfg)
    save(os.path.join(DATA, "signals.json"), hist)
    items.sort(key=lambda x: x.get("time") or "", reverse=True)
    save(os.path.join(DATA, "latest.json"), {
        "updated": NOW.isoformat(timespec="minutes"), "watchlist": cfg["watchlist"],
        "min_strength_shown": cfg["min_strength_shown"], "prices": prices, "price_errors": price_err,
        "sources": src, "items": items[:150], "stats": stats(hist),
        "signals": sorted(hist.values(), key=lambda s: (s["status"] == "wygasly", -s["strength"], s["created"]))[:200]})
    print("OK: %d cen, %d bledow cen, %d pozycji, %d sygnalow" % (len(prices), len(price_err), len(items), len(hist)))

if __name__ == "__main__": main()
