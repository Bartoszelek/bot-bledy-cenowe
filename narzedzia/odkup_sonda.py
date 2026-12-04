"""Ile dealerzy (Tavex) płacą w skupie za monety o różnej próbie, jako % wartości czystego złota."""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import zloto as Z
from zloto_parse import proba
spot = Z.spot_pln_g()[0]
print("spot zł/g:", round(spot, 2))
rows = []
for url, (n, g, c, odk) in Z.sklep_tavex().items():
    rows.append((proba(n), 100 * odk / (g * spot), 100 * c / (g * spot), g, n, url))
for r in sorted(rows, key=lambda r: (-(r[0] or 1), r[1])):
    print(f"ODK proba={r[0]} odkup={r[1]:.1f}% sprzedaz={r[2]:.1f}% {r[3]:g}g | {r[4][:60]} | {r[5]}")
