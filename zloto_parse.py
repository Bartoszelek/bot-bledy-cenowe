import re, html as H
OZ = 31.1035
def waga(t):
    t = t.lower().replace(',', '.')
    m = re.search(r'(\d+(?:\.\d+)?)\s*(g|gr|gram)\b', t)
    if m: return float(m.group(1))
    m = re.search(r'(1/\d+|\d+(?:\.\d+)?)\s*(oz|uncj|uncji|uncja|ounce)', t)
    if m:
        v = m.group(1); v = 1/float(v.split('/')[1]) if '/' in v else float(v)
        return round(v*OZ, 3)
    return None
def cena(s):
    s = s.replace('\xa0',' ').replace(' ','').replace(' ','')
    s = s.replace('.', '').replace(',', '.') if re.search(r',\d{2}$', s) else s.replace(',', '')
    try: return float(s)
    except: return None
PRICE = re.compile(r'(\d{1,3}(?:[ \xa0 .]\d{3})*(?:,\d{2})?|\d+(?:,\d{2})?)\s*(?:&nbsp;)?\s*(?:zł|PLN|z&#322;)')
def produkty(h, baza):
    out = {}
    for m in re.finditer(r'<a\b[^>]*href="([^"#]+)"[^>]*>(.*?)</a>', h, re.S|re.I):
        href, txt = m.group(1), H.unescape(re.sub(r'<[^>]+>', ' ', m.group(2)))
        txt = re.sub(r'\s+', ' ', txt).strip()
        if not txt or len(txt) > 200: continue
        low = txt.lower()
        if not re.search(r'zło|zlot|gold|krugerrand|maple|filharmonik|bizon|buffalo|kangur|britannia|eagle|orzeł|orzel|lunar', low): continue
        if re.search(r'srebr|silver|platyn|pallad|miedz|miedź|pozłac|pozlac|biżuter|bizuter|kolczyk|naszyjnik|zawieszk|łańcusz|pierścion|medalik|krzyżyk', low): continue
        w = waga(txt)
        if not w or w < 0.9 or w > 21: continue
        okno = H.unescape(h[m.end(): m.end()+2500])
        p = PRICE.search(okno)
        if not p: continue
        c = cena(p.group(1))
        if not c or c < 200: continue
        url = href if href.startswith('http') else baza.rstrip('/') + '/' + href.lstrip('/')
        if url not in out: out[url] = (txt, w, c)
    return out
