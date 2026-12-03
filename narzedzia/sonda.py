"""Sprawdza z GitHuba, które strony sklepów da się czytać (status, rozmiar, ceny w HTML)."""
import re, sys, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36", "Accept-Language": "pl-PL,pl;q=0.9"}
for u in sys.argv[1:]:
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30)
        h = r.read().decode("utf-8", "replace")
        ceny = re.findall(r"\d[\d \xa0.]{2,9},\d{2}\s*(?:zł|PLN|€)", h)
        print(f"OK {r.status} {len(h)} ceny={len(ceny)} {u} | {ceny[:3]}")
        if "--ctx" in sys.argv[0:1] or True:
            for m in list(re.finditer(r"\d[\d \xa0.]{2,9},\d{2}\s*(?:zł|PLN|€)", h))[:2]:
                print("   CTX:", re.sub(r"\s+", " ", h[max(0, m.start()-1500):m.end()+600]))
        for k in ("wp-json", "woocommerce", "prestashop", "shopify", "__NEXT_DATA__", "skup", "odkup", "Ankauf"):
            if k.lower() in h.lower(): print("   ma:", k)
    except Exception as e:
        print(f"ERR {u} {e}")
