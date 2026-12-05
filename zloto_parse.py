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
        if not re.search(r'zło|zlot|gold|krugerrand|suweren|sovereign|napoleon|dukat|rubl|frank|gulden|maple|filharmonik|bizon|buffalo|kangur|britannia|eagle|orzeł|orzel|lunar', low): continue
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
    low = t.lower()
    for rx, fine, _ in MONETY:
        if re.search(rx, low) and not re.search(r"\d+\s*x\s*\d", low):
            return fine
    w = waga(t)
    if not w:
        return None
    m = re.search(r"(\d+)\s*x\s*\d", low)
    if m:
        w *= int(m.group(1))
    oz = bool(re.search(r"(1/\d+|\d+(?:[.,]\d+)?)\s*(oz|uncj|uncji|uncja|ounce|unze)", low))
    p = proba(t)
    if oz and not re.search(r"\d+(?:[.,]\d+)?\s*(g|gr|gram)\b", low):
        return w if (p is None or p >= 0.9) else None
    if p is not None:
        return round(w * p, 3)
    if re.search(r"sztab|bar\b|barren|certicard|minted|odlew", low) and not re.search(r"monet|coin|münze", low):
        return round(w * 0.9999, 3)
    return None

# Klasyczne monety bulionowe: (wzorzec nazwy, gramy czystego złota, odkup jako ułamek wartości czystego złota).
# Odkup zmierzony w skupie Tavex 2026-12-04 (cena skupu / (czyste g × spot)); sztabki 999,9 ≈ 1,00.
MONETY = [
    (r"krugerrand.*1\s*oz|krugerrand.*1\s*uncj", 31.103, 0.99),
    (r"(1/2|pół|pol|half|polowa|połowa)\s*(suweren|sovereign)|(suweren|sovereign)\w*\s*1/2", 3.661, 1.0),
    (r"suweren|sovereign", 7.322, 1.0),
    (r"\b10\s*frank", 2.903, 0.98),
    (r"\b20\s*frank|napoleon|helvetia|marianna", 5.806, 0.98),
    (r"20\s*marek|20\s*mark", 7.168, 0.97),
    (r"10\s*marek|10\s*mark", 3.584, 0.99),
    (r"4\s*dukat|czworak", 13.763, 0.98),
    (r"dukat", 3.442, 0.99),
    (r"10\s*gulden", 6.056, 1.0),
    (r"10\s*kor[oó]n|10\s*kroner", 4.032, 0.99),
    (r"\b15\s*rubl", 11.613, 1.0),
    (r"\b7[.,]5\s*rubl", 5.806, 1.0),
    (r"\b10\s*rubl", 7.742, 1.0),
    (r"\b5\s*rubl", 3.871, 1.0),
]

# Odkup dla pozostałych prób (ułamek wartości czystego złota). Wysokie próby bulionowe ≈ pełna wartość;
# niższe próby (monety kolekcjonerskie 900, złoto jubilerskie 750/585/375/333) skupy płacą wyraźnie mniej.
ODKUP_PROBA = [(0.995, 1.0), (0.98, 0.98), (0.9, 0.95), (0.58, 0.92), (0.0, 0.88)]  # 585/750: skup Mennicy Skarbowej 91,8% (5.12)

def wsp_odkupu(t):
    """Jaką część wartości czystego złota realnie odzyskasz przy sprzedaży do skupu."""
    low = t.lower()
    for rx, _, wsp in MONETY:
        if re.search(rx, low): return wsp
    p = proba(t)
    if p is None:
        return 1.0 if re.search(r"oz|uncj|sztab|bar\b", low) else 0.95
    for prog, wsp in ODKUP_PROBA:
        if p >= prog: return wsp
    return 0.8

# Tylko sztabki i monety. Biżuteria, ozdoby, obrazki, pocztówki, figurki itp. są odrzucane.
INWEST = re.compile(r"sztab|monet|coin|münze|muenze|barren|\bbar\b|krugerrand|suweren|sovereign|dukat|frank|filharmonik|maple|liść klon|lisc klon|britannia|kangur|eagle|orzeł|orzel|bizon|buffalo|panda|lunar|kookaburra|koala|gulden|rubli|marek|\boz\b|uncj", re.I)
OZDOBY = re.compile(r"biżuter|bizuter|jewel|schmuck|pierścion|pierscion|obrącz|obracz|kolczyk|naszyjnik|łańcusz|lancusz|bransolet|wisior|zawieszk|medalik|krzyżyk|broszk|spinki|zegar|watch|figurk|statuet|obraz|widok|pocztówk|pocztowk|grafik|plakat|ramk|dekorac|ozdob|płatk|platk|listk|płatek|kartk|banknot|replik|kopia|pozłac|pozlac|złocon|zlocon|platerow|gold plated|vergoldet|szkatuł|etui|kapsel|pudeł", re.I)
def inwestycyjne(t):
    return bool(INWEST.search(t)) and not OZDOBY.search(t)
