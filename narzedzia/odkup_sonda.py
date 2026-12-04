"""Tavex: wszystkie produkty złota z ceną sprzedaży i skupu (do oceny dyskonta przy odkupie monet o niższej próbie)."""
import sys, os, re, json, html as H
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import zloto as Z
spot = Z.spot_pln_g()[0]
print("spot zł/g:", round(spot, 2))
seen = set()
for path in ["/zloto/"] + [f"/zloto/page/{n}/" for n in range(2, 16)]:
    try: h = Z.get("https://tavex.pl" + path)
    except Exception as e: print("koniec", path, e); break
    n = 0
    for m in re.finditer(r"data-type=\"sell\"[^>]*data-pricelist='([^']+)'", h):
        przed = h[max(0, m.start() - 4000): m.start()]
        t = re.findall(r"<h3[^>]*>(.*?)</h3>", przed, re.S)
        if not t: continue
        nazwa = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", t[-1]))).strip()
        if nazwa in seen: continue
        seen.add(nazwa); n += 1
        try:
            pl = json.loads(H.unescape(m.group(1)))
            c = float(pl["sell"][0]["price"]); o = float(pl["buy"][0]["price"])
        except Exception: continue
        print(f"TVX {c:10.2f} {o:10.2f} {100*o/c:5.1f}% | {nazwa}")
    if n == 0: break
