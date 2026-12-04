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
        w = czyste(txt)
        if not w or w < 0.9 or w > 21: continue
        okno = H.unescape(h[m.end(): m.end()+2500])
        p = PRICE.search(okno)
        if not p: continue
        c = cena(p.group(1))
        if not c or c < 200: continue
        url = href if href.startswith('http') else baza.rstrip('/') + '/' + href.lstrip('/')
        if url not in out: out[url] = (txt, w, c)
    return out

def proba(t):
    """Próba złota z opisu (ułamek), albo None gdy nie podano."""
    s = t.lower().replace(",", ".")
    m = re.search(r"(?:pr\.?|próba|proba|au|fine(?:ness)?)\s*0?\.?(999\.9|9999|999|995|986|958|917|916|900|750|585|583|375|333)\b", s) \
        or re.search(r"\b(999\.9|9999|999|995|986|958|917|916|900|750|585|583)\b(?!\s*(?:zł|pln|g\b|szt))", s)
    if m:
        v = m.group(1).replace(".", "")
        return {"9999": 0.9999, "999": 0.999, "995": 0.995, "986": 0.986, "958": 0.958, "917": 0.9167, "916": 0.9167,
                "900": 0.9, "750": 0.75, "585": 0.585, "583": 0.583, "375": 0.375, "333": 0.333}[v]
    m = re.search(r"\b(24|22|18|14|9)\s*(?:k|kt|karat\w*|ct)\b", s)
    if m:
        return int(m.group(1)) / 24
    return None

def czyste(t):
    """Gramy czystego złota albo None, gdy nie da się tego pewnie ustalić.
    • uncje przy monetach i sztabkach bulionowych oznaczają czystą zawartość,
    • gramy liczymy razy próbę; sztabka bez podanej próby = 999,9 (standard LBMA),
    • moneta podana w gramach bez próby = nieznane (np. kolekcjonerskie NBP mają 900)."""
    w = waga(t)
    if not w:
        return None
    low = t.lower()
    oz = bool(re.search(r"(1/\d+|\d+(?:[.,]\d+)?)\s*(oz|uncj|uncji|uncja|ounce|unze)", low))
    p = proba(t)
    if oz and not re.search(r"\d+(?:[.,]\d+)?\s*(g|gr|gram)\b", low):
        return w if (p is None or p >= 0.9) else None
    if p is not None:
        return round(w * p, 3)
    if re.search(r"sztab|bar\b|barren|certicard|minted|odlew", low) and not re.search(r"monet|coin|münze", low):
        return round(w * 0.9999, 3)
    return None
