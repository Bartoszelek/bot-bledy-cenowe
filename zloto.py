"""Złoto 1–20 g: marża ponad aktualną cenę spot z renomowanych sklepów i z Peppera."""
import json, re, time, html as H, urllib.request
from zloto_parse import produkty, waga

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
      "Accept-Language": "pl-PL,pl;q=0.9"}
OZ = 31.1035

def get(url, timeout=40):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")

def spot_pln_g():
    """Aktualna cena 1 g czystego złota w PLN (spot USD × kurs NBP). Zapas: cena złota NBP."""
    try:
        usd = json.loads(get("https://api.gold-api.com/price/XAU"))["price"]
        kurs = json.loads(get("https://api.nbp.pl/api/exchangerates/rates/a/usd/?format=json"))["rates"][0]["mid"]
        return usd * kurs / OZ, f"spot {usd:.0f} USD/oz × {kurs:.4f}"
    except Exception as e:
        print("spot: błąd", e)
        c = json.loads(get("https://api.nbp.pl/api/cenyzlota/?format=json"))[0]["cena"]
        return c, "cena złota NBP"

def sklep_mennica_skarbowa():
    out = {}
    for kat in ["zlote-sztabki", "zlote-monety"]:
        for s in (1, 2, 3):
            try:
                h = get(f"https://www.mennicaskarbowa.pl/zloto/{kat}/" + (f"?page={s}" if s > 1 else ""))
            except Exception as e:
                print("MS:", e); break
            out.update(produkty(h, "https://www.mennicaskarbowa.pl"))
    return out

def sklep_mennica_polska():
    out = {}
    for fraza in ["sztabka złota", "złota moneta", "uncji złota"]:
        try:
            d = json.loads(get("https://inwestycje.mennica.com.pl/wp-json/wc/store/v1/products?per_page=100&search=" + urllib.request.quote(fraza)))
        except Exception as e:
            print("MP:", e); continue
        for p in d:
            if not p.get("is_in_stock"): continue
            nazwa = H.unescape(p["name"])
            if re.search(r"zestaw|srebr|platyn|pallad", nazwa, re.I): continue
            w = waga(nazwa)
            if not w or w < 0.9 or w > 21: continue
            c = int(p["prices"]["price"]) / 10 ** p["prices"]["currency_minor_unit"]
            out[p["permalink"]] = (nazwa, w, c)
    return out

def sklep_tavex():
    out = {}
    for path in ["/zloto/"] + [f"/zloto/page/{n}/" for n in range(2, 7)]:
        try:
            out.update(produkty(get("https://tavex.pl" + path), "https://tavex.pl"))
        except Exception as e:
            print("Tavex:", e)
    return out

SKLEPY = {"Mennica Skarbowa": sklep_mennica_skarbowa, "Mennica Polska": sklep_mennica_polska, "Tavex": sklep_tavex}

def oferty():
    wszystkie = []
    for nazwa, f in SKLEPY.items():
        try:
            p = f()
        except Exception as e:
            print(nazwa, "błąd", e); p = {}
        print(f"{nazwa}: produktów złota 1–20 g: {len(p)}")
        for url, (t, w, c) in p.items():
            wszystkie.append({"sklep": nazwa, "url": url, "nazwa": t, "g": w, "cena": c})
    return wszystkie

def koszyk(g):
    for k in (1, 2, 2.5, 3.11, 5, 7.78, 10, 15.55, 20):
        if abs(g - k) < 0.2: return k
    return round(g, 1)
