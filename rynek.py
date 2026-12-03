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
    usd_hist = {d: v["usd"] for d, v in hist.items() if v.get("usd")}
    def usd_na(d):
        prev = [k for k in sorted(usd_hist) if k <= d]
        return usd_hist[prev[-1]] if prev else None
    for sym, klucz, dziel in (("GC=F", "au_g", OZ), ("SI=F", "ag_oz", 1)):
        try:
            j = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=15d&interval=1d"))["chart"]["result"][0]
            for ts, cl in zip(j["timestamp"], j["indicators"]["quote"][0]["close"]):
                d = time.strftime("%Y-%m-%d", time.gmtime(ts + 3600 * 6))
                u = usd_na(d)
                if cl and u:
                    hist.setdefault(d, {}).setdefault(klucz, cl * u / dziel)
        except Exception as e:
            print("yahoo", sym, e)

def zmiana(a, b):
    return f"{100*(a/b-1):+.1f}%" if a and b else " –"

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
             f"Tydzień (od {tydz[8:10]}.{tydz[5:7]}): złoto {zmiana(c['au_g'], hist[tydz].get('au_g')).strip()}, "
             f"srebro {zmiana(c['ag_oz'], hist[tydz].get('ag_oz')).strip()}, USD {zmiana(c['usd'], hist[tydz].get('usd')).strip()}",
             "", "<pre>dzień złoto/g   srebro/oz  USD"]
    pokaz = dni[1:] if len(dni) > 7 else dni
    def ostatnie(klucz, przed):
        for k in reversed([k for k in sorted(hist) if k < przed]):
            if hist[k].get(klucz): return hist[k][klucz]
        return None
    for d in pokaz:
        h = hist[d]
        kol = []
        for klucz, fmt in (("au_g", "{:.0f}"), ("ag_oz", "{:.0f}"), ("usd", "{:.2f}")):
            v = h.get(klucz)
            zm = zmiana(v, ostatnie(klucz, d)).strip().replace("%", "")
            kol.append(f"{fmt.format(v)}{zm:>5}" if v else "  –      ")
        linie.append(f"{d[8:10]}.{d[5:7]} {kol[0]:<9} {kol[1]:<9} {kol[2]}")
    linie.append("</pre>zmiana w % do poprzedniego dnia")
    return "\n".join(linie)
