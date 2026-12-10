"""Jednorazowo: najtańsze złote monety 1 oz we wszystkich sklepach bota."""
import sys, os, re, json, html as H
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import zloto as Z, zloto_parse as P
orig = P.czyste
def fake(t):
    c = orig(t)
    return c / 10 if c and 30.5 < c < 31.5 and not re.search(r"proof|lunar|zestaw|\d+\s*x", t, re.I) else None
Z.czyste = P.czyste = fake
spot = Z.spot_pln_g()[0]
print("spot zł/g:", round(spot, 2), "zł/oz:", round(spot * 31.1035))
wyn = []
for nazwa, f in Z.SKLEPY.items():
    if nazwa.startswith("Tavex"): continue
    try: p = f()
    except Exception as e: print(nazwa, e); continue
    for url, v in p.items():
        if not re.search(r"monet|coin|krugerrand|filharmonik|liść|lisc|maple|kangur|britannia|orzeł|orzel|eagle|bizon|buffalo|panda", v[0], re.I): continue
        wyn.append((v[2], nazwa, v[0], url, None))
seen = set()
for path in ["/zloto/"] + [f"/zloto/page/{n}/" for n in range(2, 16)]:
    try: h = Z.get("https://tavex.pl" + path)
    except Exception: break
    n = 0
    for m in re.finditer(r"data-type=\"sell\"[^>]*data-pricelist='([^']+)'", h):
        przed = h[max(0, m.start() - 4000): m.start()]
        t = re.findall(r"<h3[^>]*>(.*?)</h3>", przed, re.S); l = re.findall(r'href="(https://tavex\.pl/[^"#?]+/)"', przed)
        if not t or not l: continue
        nazwa = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", t[-1]))).strip()
        if nazwa in seen: continue
        seen.add(nazwa); n += 1
        if not re.search(r"moneta", nazwa, re.I) or not fake(nazwa): continue
        pl = json.loads(H.unescape(m.group(1)))
        wyn.append((float(pl["sell"][0]["price"]), "Tavex", nazwa, l[-1], float(pl["buy"][0]["price"])))
    if n == 0: break
for c, s, n, u, o in sorted(wyn)[:15]:
    print(f"OZ {c:9.0f} zł  marża {100*(c/(spot*31.1035)-1):4.1f}%  odkup={o} | {s} | {n} | {u}")
