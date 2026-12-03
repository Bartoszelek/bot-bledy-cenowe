"""Raport rynkowy: złoto, srebro, USD/PLN, tydzień dzień po dniu."""
import json, time, urllib.request
from zloto import get, OZ

def teraz_ceny():
    xau = json.loads(get("https://api.gold-api.com/price/XAU"))["price"]
    xag = json.loads(get("https://api.gold-api.com/price/XAG"))["price"]
    usd = json.loads(get("https://api.nbp.pl/api/exchangerates/rates/a/usd/?format=json"))["rates"][0]["mid"]
    return {"au_g": xau * usd / OZ, "au_oz_usd": xau, "ag_oz": xag * usd, "ag_oz_usd": xag, "usd": usd}

def uzupelnij_historie(hist):
    """Wypełnia brakujące dni: złoto i USD z NBP, srebro ze stooq (jeśli dostępne)."""
    try:
        for r in json.loads(get("https://api.nbp.pl/api/exchangerates/rates/a/usd/last/10/?format=json"))["rates"]:
            hist.setdefault(r["effectiveDate"], {}).setdefault("usd", r["mid"])
    except Exception as e:
        print("NBP historia:", e)
    for sym, klucz, dziel in (("xaupln", "au_g", OZ), ("xagpln", "ag_oz", 1)):
        try:
            csv = get(f"https://stooq.pl/q/d/l/?s={sym}&i=d", timeout=20).strip().splitlines()
            for l in csv[-10:]:
                p = l.split(",")
                if len(p) >= 5 and p[0][:2] == "20":
                    hist.setdefault(p[0], {}).setdefault(klucz, float(p[4]) / dziel)
        except Exception as e:
            print("stooq", sym, e)

def zmiana(a, b):
    return f"{100*(a/b-1):+.1f}%" if a and b else "  –  "

def raport(stan):
    hist = stan.setdefault("rynek", {})
    c = teraz_ceny()
    dzis = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 3600))
    hist[dzis] = {"au_g": c["au_g"], "ag_oz": c["ag_oz"], "usd": c["usd"]}
    uzupelnij_historie(hist)
    for k in sorted(hist)[:-30]:
        hist.pop(k)
    dni = sorted(hist)[-8:]
    tydz = dni[0]
    linie = [f"💹 Rynek, {time.strftime('%d.%m %H:%M', time.gmtime(time.time() + 3600))}",
             f"🥇 Złoto: {c['au_g']:.2f} zł/g · {c['au_g']*OZ:,.0f} zł/oz · {c['au_oz_usd']:,.0f} $/oz".replace(",", " "),
             f"🥈 Srebro: {c['ag_oz']:.2f} zł/oz · {c['ag_oz_usd']:.2f} $/oz",
             f"💵 USD/PLN: {c['usd']:.4f}",
             f"Tydzień (od {tydz[8:10]}.{tydz[5:7]}): złoto {zmiana(c['au_g'], hist[tydz].get('au_g'))}, "
             f"srebro {zmiana(c['ag_oz'], hist[tydz].get('ag_oz'))}, USD {zmiana(c['usd'], hist[tydz].get('usd'))}",
             "", "<pre>dzień   złoto zł/g      srebro zł/oz     USD"]
    poprz = None
    for d in dni[1:] if len(dni) > 7 else dni:
        h = hist[d]
        p = hist[poprz] if poprz else hist.get(dni[dni.index(d) - 1], {}) if dni.index(d) > 0 else {}
        au = f"{h['au_g']:.2f} {zmiana(h.get('au_g'), p.get('au_g')):>6}" if h.get("au_g") else "   –          "
        ag = f"{h['ag_oz']:.2f} {zmiana(h.get('ag_oz'), p.get('ag_oz')):>6}" if h.get("ag_oz") else "   –          "
        us = f"{h['usd']:.4f} {zmiana(h.get('usd'), p.get('usd')):>6}" if h.get("usd") else "  –"
        linie.append(f"{d[8:10]}.{d[5:7]}  {au:<15} {ag:<15} {us}")
        poprz = d
    linie.append("</pre>")
    return "\n".join(linie)
