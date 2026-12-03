import re, json, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"}
h = urllib.request.urlopen(urllib.request.Request("https://www.olx.pl/oferty/q-sztabka-z%C5%82ota/", headers=UA), timeout=30).read().decode()
m = re.search(r'window\.__PRERENDERED_STATE__\s*=\s*("(?:\\.|[^"\\])*")', h)
print("state", bool(m))
if m:
    st = json.loads(json.loads(m.group(1)))
    print(list(st.keys()))
    ads = st.get("listing", {}).get("listing", {}).get("ads", [])
    print("ads", len(ads))
    for a in ads[:3]:
        print(json.dumps({k: a.get(k) for k in ("title", "price", "url", "isBusiness", "user", "location", "createdTime", "isPromoted")}, ensure_ascii=False)[:800])
