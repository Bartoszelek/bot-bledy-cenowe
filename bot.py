"""Bot błędów cenowych: Pepper.pl, mydealz.de, hotukdeals.com -> Telegram.
Etap 1 (kod, 0 tokenów): tylko nowe wpisy, twarde filtry.
Etap 2 (opcjonalnie model): ocena krótkiej listy, gdy ustawiono ANTHROPIC_API_KEY.
"""
import html, json, os, re, sys, time, urllib.request, urllib.parse

STAN = "stan.json"
CFG = json.load(open("config.json", encoding="utf-8"))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
      "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8"}

def get(url, timeout=40):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")

def watki(host, path):
    """Zwraca listę wątków z listingu (dane z atrybutów data-vue3)."""
    h = get(f"https://{host}{path}")
    out = []
    for m in re.finditer(r"data-vue3='([^']*)'", h):
        raw = html.unescape(m.group(1))
        if '"ThreadMainListItemNormalizer"' not in raw:
            continue
        try:
            out.append(json.loads(raw)["props"]["thread"])
        except Exception:
            pass
    return out

RX = lambda lista: re.compile("|".join(lista), re.I)
SLOWA_BLAD = RX(CFG["slowa_blad_cenowy"])
WYKLUCZ = RX(CFG["wyklucz_slowa"])
DARMOWE = RX(CFG["darmowe_cyfrowe"])
SMART = RX(CFG["smart_home_slowa"])

def ocen_kodem(t, kurs):
    """Zwraca (czy_kandydat, rabat, cena_pln, stara_pln, powod)."""
    if t.get("type") != "Deal" or t.get("isExpired") or t.get("status") != "Activated":
        return False, 0, 0, 0, ""
    tytul = t.get("title", "")
    opis = t.get("listCardDescription", "") or ""
    tekst = f"{tytul} {opis}"
    grupa = (t.get("mainGroup") or {}).get("threadGroupName", "")
    if WYKLUCZ.search(tekst):
        return False, 0, 0, 0, ""
    cena = float(t.get("price") or 0)
    stara = float(t.get("nextBestPrice") or 0)
    rabat = round(100 * (1 - cena / stara)) if stara > 0 else 0
    cena_pln, stara_pln = cena * kurs, stara * kurs
    slowo = SLOWA_BLAD.search(tekst)
    if cena == 0 and not slowo and (DARMOWE.search(tekst) or DARMOWE.search(grupa)):
        return False, rabat, cena_pln, stara_pln, ""
    if slowo:
        return True, rabat, cena_pln, stara_pln, f"słowo „{slowo.group(0)}”"
    if rabat >= CFG["min_rabat_proc"] and stara_pln >= CFG["min_stara_cena_pln"]:
        return True, rabat, cena_pln, stara_pln, f"rabat {rabat}%"
    return False, rabat, cena_pln, stara_pln, ""

def ocen_modelem(k):
    """Krótka weryfikacja przez Claude. Zwraca (pewnosc 0-10, uzasadnienie) albo None."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic
        client = anthropic.Anthropic()
        t = k["t"]
        prompt = (
            "Oceń, czy ta okazja z portalu okazji to prawdziwy błąd cenowy lub wyjątkowo dobra okazja "
            "(cena znacznie poniżej rynkowej, nie sztucznie zawyżona 'cena przed obniżką', nie kupon/losowanie). "
            "Odpowiedz wyłącznie JSON: {\"pewnosc\": 0-10, \"powod\": \"jedno zdanie po polsku\"}.\n\n"
            f"Tytuł: {t.get('title')}\nSklep: {(t.get('merchant') or {}).get('merchantName') or t.get('linkHost')}\n"
            f"Cena: {k['cena_pln']:.2f} zł, cena przed obniżką: {k['stara_pln']:.2f} zł (rabat {k['rabat']}%)\n"
            f"Temperatura na portalu: {t.get('temperature')}, komentarzy: {t.get('commentCount')}\n"
            f"Opis: {(t.get('listCardDescription') or '')[:600]}"
        )
        r = client.messages.create(
            model=CFG.get("model", "claude-opus-5-5"), max_tokens=1024,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": prompt}],
        )
        if r.stop_reason == "refusal":
            return None
        txt = "".join(b.text for b in r.content if b.type == "text")
        j = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
        return int(j.get("pewnosc", 0)), str(j.get("powod", ""))
    except Exception as e:
        print("model: błąd", e, file=sys.stderr)
        return None

def tg(method, **params):
    tok = os.environ["TELEGRAM_TOKEN"]
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/{method}", data=data, timeout=20) as r:
        return json.loads(r.read())

def chat_id(stan):
    cid = os.environ.get("TELEGRAM_CHAT_ID") or str(CFG.get("telegram_chat_id") or "") or stan.get("chat_id")
    if cid:
        if not stan.get("powitano"):
            tg("sendMessage", chat_id=cid, text="✅ Bot błędów cenowych połączony. Od teraz tu będą powiadomienia.")
            stan["powitano"] = 1
        return cid
    upd = tg("getUpdates").get("result", [])
    for u in reversed(upd):
        msg = u.get("message") or u.get("channel_post") or {}
        if msg.get("chat", {}).get("id"):
            stan["chat_id"] = str(msg["chat"]["id"])
            tg("sendMessage", chat_id=stan["chat_id"], text="✅ Bot błędów cenowych połączony. Od teraz tu będą powiadomienia.")
            stan["powitano"] = 1
            return stan["chat_id"]
    print("Brak chat_id: napisz cokolwiek do swojego bota w Telegramie.", file=sys.stderr)
    return None

def main():
    stan = json.load(open(STAN, encoding="utf-8")) if os.path.exists(STAN) else {}
    widziane = set(stan.get("widziane", []))
    pierwszy = not widziane
    kandydaci = []
    for zr in CFG["zrodla"]:
        nowe = []
        pierwszy_zr = not any(w.startswith(zr["host"] + ":") for w in widziane)
        for strona in range(1, CFG["max_stron"] + 1):
            try:
                lista = watki(zr["host"], zr["sciezka"] + (f"?page={strona}" if strona > 1 else ""))
            except Exception as e:
                print(f"{zr['host']}: błąd pobierania {e}", file=sys.stderr)
                break
            swieze = [t for t in lista if f"{zr['host']}:{t['threadId']}" not in widziane]
            nowe += swieze
            if len(swieze) < len(lista) or not lista or pierwszy_zr:
                break
        print(f"{zr['host']}: nowych {len(nowe)}")
        for t in nowe:
            widziane.add(f"{zr['host']}:{t['threadId']}")
            ok, rabat, c, s, powod = ocen_kodem(t, zr["kurs_pln"])
            if ok and not pierwszy_zr:
                kandydaci.append({"t": t, "zr": zr, "rabat": rabat, "cena_pln": c, "stara_pln": s, "powod": powod})
    print(f"kandydatów: {len(kandydaci)}")
    cid = chat_id(stan) if (kandydaci or not stan.get("chat_id")) and os.environ.get("TELEGRAM_TOKEN") else stan.get("chat_id")
    for k in kandydaci[: CFG["max_powiadomien"]]:
        ocena = ocen_modelem(k)
        if ocena and ocena[0] < CFG["min_pewnosc_modelu"]:
            print("odrzucone przez model:", k["t"]["title"], ocena)
            continue
        t, zr = k["t"], k["zr"]
        sklep = (t.get("merchant") or {}).get("merchantName") or t.get("linkHost") or "?"
        waluta = zr["waluta"]
        cena = float(t.get("price") or 0); stara = float(t.get("nextBestPrice") or 0)
        grupa = (t.get("mainGroup") or {}).get("threadGroupName", "")
        znacznik = "🏠 SMART HOME · " if SMART.search(t.get("title", "")) else ("🔌 ELEKTRONIKA · " if grupa in ("Elektronika", "Electronics", "Elektronik") else "")
        linie = [f"🚨 {znacznik}Możliwy błąd cenowy ({zr['nazwa']})", t.get("title", ""),
                 f"💰 {cena:.2f} {waluta}" + (f" zamiast {stara:.2f} {waluta} (−{k['rabat']}%)" if stara else ""),
                 f"🏬 {sklep} · 🌡 {round(t.get('temperature') or 0)}° · 💬 {t.get('commentCount', 0)}",
                 f"Powód: {k['powod']}"]
        if ocena:
            linie.append(f"🤖 Ocena: {ocena[0]}/10, {ocena[1]}")
        linie.append(f"https://{zr['host']}/promocje/{t.get('titleSlug')}-{t['threadId']}" if zr["host"] == "www.pepper.pl"
                     else t.get("shareableLink") or f"https://{zr['host']}")
        msg = "\n".join(linie)
        print(msg)
        if cid:
            try:
                tg("sendMessage", chat_id=cid, text=msg, disable_web_page_preview="false")
            except Exception as e:
                print("telegram: błąd", e, file=sys.stderr)
    stan["widziane"] = sorted(widziane)[-6000:]
    stan["ostatni_bieg"] = int(time.time())
    json.dump(stan, open(STAN, "w", encoding="utf-8"), ensure_ascii=False, indent=0)

if __name__ == "__main__":
    main()
