"""Złoto 1–20 g: marża ponad aktualną cenę spot z renomowanych sklepów i z Peppera."""
import json, re, time, html as H, urllib.request
from zloto_parse import produkty, waga, czyste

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
            w = czyste(nazwa)
            if not w or w < 0.9 or w > 21: continue
            c = int(p["prices"]["price"]) / 10 ** p["prices"]["currency_minor_unit"]
            out[p["permalink"]] = (nazwa, w, c)
    return out

def sklep_tavex():
    """Tavex podaje cenę sprzedaży i skupu (odkupu) w data-pricelist."""
    out = {}
    for path in ["/zloto/"] + [f"/zloto/page/{n}/" for n in range(2, 5)]:
        try:
            h = get("https://tavex.pl" + path)
        except Exception as e:
            print("Tavex:", path, e); break
        for m in re.finditer(r"data-type=\"sell\"[^>]*data-pricelist='([^']+)'", h):
            przed = h[max(0, m.start() - 4000): m.start()]
            if "product__price--single" not in przed[-600:]:
                continue
            linki = re.findall(r'href="(https://tavex\.pl/[^"#?]+/)"', przed)
            tytuly = re.findall(r"<h3[^>]*>(.*?)</h3>", przed, re.S)
            if not linki or not tytuly: continue
            nazwa = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", tytuly[-1]))).strip()
            if re.search(r"srebr|platyn|pallad|zestaw", nazwa, re.I): continue
            w = czyste(nazwa)
            if not w or w < 0.9 or w > 21: continue
            try:
                pl = json.loads(H.unescape(m.group(1)))
                c = float(pl["sell"][0]["price"]); odk = float(pl["buy"][0]["price"])
            except Exception:
                continue
            out[linki[-1]] = (nazwa, w, c, odk)
    return out

def sklep_mennica_kapitalowa():
    out = {}
    for q in ["sztabka+zlota", "moneta+zlota"]:
        try:
            out.update(produkty(get(f"https://mennicakapitalowa.pl/search.php?text={q}"), "https://mennicakapitalowa.pl"))
        except Exception as e:
            print("Mennica Kapitałowa:", e)
    return out

def sklep_olx():
    """OLX: tylko ogłoszenia firm (isBusiness), tylko złote sztabki i monety 1–20 g."""
    out = {}
    for q in ["sztabka-złota", "złota-moneta", "krugerrand", "uncja-złota", "złoto-inwestycyjne"]:
        try:
            h = get("https://www.olx.pl/oferty/q-" + urllib.request.quote(q) + "/")
            m = re.search(r'window\.__PRERENDERED_STATE__\s*=\s*("(?:\\.|[^"\\])*")', h)
            ads = json.loads(json.loads(m.group(1)))["listing"]["listing"]["ads"]
        except Exception as e:
            print("OLX:", q, e); continue
        for a in ads:
            t = a.get("title") or ""
            if not a.get("isBusiness") or not a.get("price"): continue
            if not re.search(r"zło|zlot|gold|krugerrand|suweren|sovereign|napoleon", t, re.I): continue
            if re.search(r"skup|srebr|pozłac|złocon|biżuter|bizuter|pierścion|łańcusz|kolczyk|replika|kopia|medal", t, re.I): continue
            w = czyste(t)
            c = ((a["price"].get("regularPrice") or {}).get("value"))
            if not w or w < 0.9 or w > 21 or not c: continue
            firma = (a.get("user") or {}).get("company_name") or (a.get("user") or {}).get("name") or "firma"
            out[a["url"]] = (f"{t} [{firma}]", w, float(c))
    return out

def sklep_allegro():
    """Allegro przez oficjalne API (client_credentials). Tylko firmy z odznaką Super Sprzedawcy."""
    import base64, os
    cid, sec = os.environ.get("ALLEGRO_CLIENT_ID"), os.environ.get("ALLEGRO_CLIENT_SECRET")
    if not cid or not sec:
        return {}
    req = urllib.request.Request("https://allegro.pl/auth/oauth/token?grant_type=client_credentials", method="POST",
                                 headers={"Authorization": "Basic " + base64.b64encode(f"{cid}:{sec}".encode()).decode()})
    tok = json.loads(urllib.request.urlopen(req, timeout=30).read())["access_token"]
    out = {}
    for fraza in ["sztabka złota", "złota moneta", "krugerrand", "złota moneta uncja"]:
        u = "https://api.allegro.pl/offers/listing?limit=60&phrase=" + urllib.request.quote(fraza)
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": f"Bearer {tok}",
                                       "Accept": "application/vnd.allegro.public.v1+json"}), timeout=30)
            d = json.loads(r.read())
        except Exception as e:
            print("Allegro:", fraza, e); continue
        for o in d.get("items", {}).get("promoted", []) + d.get("items", {}).get("regular", []):
            t = o.get("name") or ""
            sel = o.get("seller") or {}
            if not (sel.get("company") and sel.get("superSeller")): continue
            if not re.search(r"zło|zlot|gold|krugerrand|suweren|sovereign|napoleon", t, re.I): continue
            if re.search(r"srebr|pozłac|złocon|platerow|biżuter|bizuter|pierścion|łańcusz|kolczyk|replik|kopia|medal|kolorowan", t, re.I): continue
            w = czyste(t)
            try: c = float(o["sellingMode"]["price"]["amount"])
            except Exception: continue
            if not w or w < 0.9 or w > 21: continue
            out[f"https://allegro.pl/oferta/{o['id']}"] = (t, w, c)
    return out

SKLEPY = {"Mennica Skarbowa": sklep_mennica_skarbowa, "Mennica Polska": sklep_mennica_polska, "Tavex": sklep_tavex, "Mennica Kapitałowa": sklep_mennica_kapitalowa, "OLX (firmy)": sklep_olx, "Allegro (Super Sprzedawcy)": sklep_allegro}

def oferty():
    wszystkie = []
    for nazwa, f in SKLEPY.items():
        try:
            p = f()
        except Exception as e:
            print(nazwa, "błąd", e); p = {}
        print(f"{nazwa}: produktów złota 1–20 g: {len(p)}")
        from zloto_parse import inwestycyjne
        for url, v in p.items():
            t, w, c = v[:3]
            if not inwestycyjne(t): continue
            wszystkie.append({"sklep": nazwa, "url": url, "nazwa": t, "g": w, "cena": c, "odkup": v[3] if len(v) > 3 else None})
    return wszystkie

def koszyk(g):
    for k in (1, 2, 2.5, 3.11, 5, 7.78, 10, 15.55, 20):
        if abs(g - k) < 0.2: return k
    return round(g, 1)
