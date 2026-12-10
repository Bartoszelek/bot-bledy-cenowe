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
    if "reply_markup" in params and not isinstance(params["reply_markup"], str):
        params["reply_markup"] = json.dumps(params["reply_markup"])
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/{method}", data=data, timeout=25) as r:
        return json.loads(r.read())

def chat_id(stan):
    cid = os.environ.get("TELEGRAM_CHAT_ID") or str(CFG.get("telegram_chat_id") or "") or stan.get("chat_id")
    if cid and not stan.get("powitano"):
        tg("sendMessage", chat_id=cid, text="✅ Bot złota połączony. Od teraz tu będą powiadomienia.")
        stan["powitano"] = 1
    return cid

# ---------- „Nie interesuje mnie” ----------
POMOC = ("Jak ukrywać oferty:\n• przycisk 🚫 pod powiadomieniem ukrywa tę ofertę,\n• przycisk 🙈 ukrywa podobne (ten sam produkt),\n"
         "• napisz „nie interesuje <słowo>”, np. „nie interesuje iphone”, a nie pokażę już nic z tym słowem,\n"
         "• „lista” pokazuje ukryte słowa, „przywróć <słowo>” cofa ukrycie.")

def podobne_klucz(tytul):
    slowa = [w for w in re.findall(r"[a-ząćęłńóśźż0-9]+", tytul.lower()) if len(w) > 2][:4]
    return " ".join(slowa)

def ukryte(stan, tytul, klucz_id):
    if klucz_id in stan.get("ukryte_id", []):
        return True
    t = tytul.lower()
    return any(s in t for s in stan.get("ukryte_slowa", []))

def odbierz_odpowiedzi(stan, cid):
    """Czyta przyciski i wiadomości z Telegrama i aktualizuje listę ukrytych."""
    try:
        r = tg("getUpdates", offset=stan.get("tg_offset", 0), timeout=0)
    except Exception as e:
        print("telegram getUpdates:", e, file=sys.stderr); return
    if not r.get("ok"):
        print("telegram getUpdates nie ok:", r, file=sys.stderr); return
    slowa = stan.setdefault("ukryte_slowa", []); ids = stan.setdefault("ukryte_id", [])
    mapa = stan.setdefault("przyciski", {})
    for u in r.get("result", []):
        stan["tg_offset"] = u["update_id"] + 1
        if "callback_query" in u:
            q = u["callback_query"]; d = q.get("data", "")
            typ, _, nr = d.partition(":")
            info = mapa.get(nr, {})
            odp = "Nie znam już tej oferty."
            if typ == "h" and info:
                ids.append(info["id"]); odp = "Ukryłem tę ofertę."
            elif typ == "p" and info:
                if info["podobne"] and info["podobne"] not in slowa: slowa.append(info["podobne"])
                ids.append(info["id"]); odp = f"Nie pokażę już: „{info['podobne']}”."
            try:
                tg("answerCallbackQuery", callback_query_id=q["id"], text=odp)
                tg("sendMessage", chat_id=cid, text="✅ " + odp)
            except Exception: pass
            continue
        m = u.get("message") or {}
        txt = (m.get("text") or "").strip()
        if not txt or str(m.get("chat", {}).get("id")) != str(cid):
            continue
        low = txt.lower()
        mm = re.match(r"^(nie interesuje( mnie)?|ukryj|nie pokazuj)\s*:?\s*(.+)$", low)
        if m.get("reply_to_message") and re.match(r"^(nie interesuje|ukryj|nie pokazuj)", low) and not (mm and mm.group(3).strip()):
            podpis = (m["reply_to_message"].get("text") or "").split("\n")
            tytul = podpis[1] if len(podpis) > 1 else ""
            k = podobne_klucz(tytul)
            if k and k not in slowa: slowa.append(k)
            odp = f"Nie pokażę już: „{k}”."
        elif mm:
            k = mm.group(3).strip(" .!\"'„”")
            if k and k not in slowa: slowa.append(k)
            odp = f"Nie pokażę już ofert ze słowem „{k}”."
        elif low.startswith(("przywróć", "przywroc", "pokazuj")):
            k = low.split(None, 1)[1].strip() if " " in low else ""
            if k in slowa: slowa.remove(k)
            odp = f"Przywróciłem „{k}”." if k else "Napisz: przywróć <słowo>."
        elif low in ("lista", "/lista"):
            odp = "Ukryte słowa:\n" + ("\n".join("• " + s for s in slowa) if slowa else "(brak)")
        else:
            odp = POMOC
        try: tg("sendMessage", chat_id=cid, text=odp)
        except Exception: pass
    stan["ukryte_id"] = ids[-3000:]

ZBIORCZE = lambda: CFG.get("tylko_zbiorcze", False)
TOP5 = []

def wyslij(stan, cid, tekst, klucz_id, tytul):
    print(tekst + "\n")
    if ZBIORCZE():
        # tryb zbiorczy: nic nie wysyłamy od razu, oferta czeka na wiadomość o 6:00 / 22:00
        k = stan.setdefault("kolejka", {})
        k[klucz_id] = {"tekst": tekst, "t": int(time.time())}
        return
    if not cid: return
    mapa = stan.setdefault("przyciski", {})
    nr = str(stan.get("nr_przycisku", 0) + 1); stan["nr_przycisku"] = int(nr)
    mapa[nr] = {"id": klucz_id, "podobne": podobne_klucz(tytul)}
    if len(mapa) > 400:
        for k in sorted(mapa, key=int)[:-400]: mapa.pop(k)
    kb = {"inline_keyboard": [[{"text": "🚫 Ukryj tę ofertę", "callback_data": f"h:{nr}"},
                               {"text": "🙈 Ukryj podobne", "callback_data": f"p:{nr}"}]]}
    try:
        tg("sendMessage", chat_id=cid, text=tekst, reply_markup=kb)
    except Exception as e:
        print("telegram: błąd", e, file=sys.stderr)

# ---------- Złoto ----------
def odkup_txt(o, wc=""):
    if not o.get("odkup"):
        if o.get("wsp", 1) < 1:
            return f"🔁 skup płaci za taką próbę ok. {100*o['wsp']:.0f}% wartości złota (marża to uwzględnia)\n{wc}"
        return ""
    return f"🔁 odkup {o['odkup']:.0f} zł · koszt kupna i sprzedaży {100*(1-o['odkup']/o['cena']):.1f}%\n{wc}"

def alert_spadku(stan, cid, spot):
    """Alert przy dużym spadku ceny złota: dzień do dnia i tydzień."""
    sc = CFG.get("spadek_alert", {})
    if not sc.get("wlaczony", True): return
    import rynek
    hist = stan.setdefault("rynek", {})
    try: rynek.uzupelnij_historie(hist)
    except Exception as e: print("spadek: historia", e); return
    dzis = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 3600))
    dni = [d for d in sorted(hist) if d < dzis and hist[d].get("au_g")]
    if len(dni) < 6: return
    wczoraj, tydz = hist[dni[-1]]["au_g"], hist[dni[-5]]["au_g"]
    dz, tg_ = 100 * (spot / wczoraj - 1), 100 * (spot / tydz - 1)
    print(f"Złoto: zmiana dzień {dz:+.2f}%, tydzień {tg_:+.2f}%")
    wyslane = stan.setdefault("spadek_wyslane", {})
    wc = CFG.get("wzrost_alert", {})
    reguly = [("dzien", dz, -sc.get("dzien_proc", 3.0), "od wczorajszego zamknięcia"),
              ("tydzien", tg_, -sc.get("tydzien_proc", 5.0), "w ciągu tygodnia (5 sesji)")]
    if wc.get("wlaczony", True):
        reguly += [("dzien_w", dz, wc.get("dzien_proc", 3.0), "od wczorajszego zamknięcia"),
                   ("tydzien_w", tg_, wc.get("tydzien_proc", 6.0), "w ciągu tygodnia (5 sesji)")]
    for typ, zm, prog, opis in reguly:
        trafione = zm <= prog if prog < 0 else zm >= prog
        if trafione and wyslane.get(typ) != dzis:
            wyslane[typ] = dzis
            if prog < 0:
                tekst = f"📉 Złoto spada: {zm:.1f}% {opis}\nTeraz {spot:.2f} zł/g ({spot*31.1035:,.0f} zł/oz). Może to dobry moment na zakup.".replace(",", " ")
            else:
                tekst = f"📈 Złoto rośnie: +{zm:.1f}% {opis}\nTeraz {spot:.2f} zł/g ({spot*31.1035:,.0f} zł/oz).".replace(",", " ")
            print(tekst)
            if ZBIORCZE():
                stan.setdefault("kolejka_rynek", []).append(tekst)
            elif cid:
                try: tg("sendMessage", chat_id=cid, text=tekst)
                except Exception as e: print("telegram:", e, file=sys.stderr)

def zloto(stan, cid, pepper_zloto):
    zc = CFG.get("zloto", {})
    if not zc.get("wlaczone", True): return
    import zloto as Z
    spot, zrodlo = Z.spot_pln_g()
    prog = zc.get("max_marza_proc", 2.0)
    print(f"Złoto: {spot:.2f} zł/g ({zrodlo}), próg marży {prog}%")
    try: alert_spadku(stan, cid, spot)
    except Exception as e: print("spadek: błąd", e, file=sys.stderr)
    oferty = Z.oferty() + pepper_zloto
    from zloto_parse import wsp_odkupu
    for o in oferty:
        # marża liczona względem realnej wartości odsprzedaży (czyste złoto × spot × typowy odkup dla tej próby)
        o["wsp"] = wsp_odkupu(o["nazwa"])
        o["marza"] = 100 * (o["cena"] / (o["g"] * spot * o["wsp"]) - 1)
    oferty = [o for o in oferty if o["marza"] > -20]
    if os.environ.get("RAPORT_TERAZ") == "true":
        for o in sorted(oferty, key=lambda o: o["marza"])[:20]:
            print(f"DBG {o['marza']:5.1f}% {o['g']:6.2f}g {o['cena']:9.2f} odk={o.get('odkup')} {o['sklep']} | {o['nazwa'][:50]} | {o['url']}")
    alerty = stan.setdefault("zloto_alerty", {})
    teraz = time.time()
    for o in sorted(oferty, key=lambda o: o["marza"]):
        if o["marza"] >= prog: break
        if ukryte(stan, o["nazwa"], o["url"]): continue
        poprz = alerty.get(o["url"])
        if poprz and o["cena"] >= poprz["cena"] and teraz - poprz["t"] < 24 * 3600: continue
        alerty[o["url"]] = {"cena": o["cena"], "t": teraz}
        tekst = (f"🚨🥇 BŁĄD CENOWY ZŁOTO: marża {o['marza']:.1f}% ponad spot\n{o['nazwa']}\n"
                 f"💰 {o['cena']:.2f} zł · {o['g']:g} g czystego złota · {o['cena']/o['g']:.2f} zł/g\n"
                 f"📈 spot {spot:.2f} zł/g · 🏬 {o['sklep']}\n" + odkup_txt(o) + f"{o['url']}")
        wyslij(stan, cid, tekst, o["url"], o["nazwa"])
    # zestawienie top 5 najniższych marż, 2 razy dziennie (godziny czasu polskiego z config.json)
    pl = time.gmtime(teraz + 3600)
    dzis = time.strftime("%Y-%m-%d", pl)
    godziny = sorted(zc.get("zestawienie_godziny", [8, 18]))
    slot = max([g for g in godziny if pl.tm_hour >= g], default=None)
    if ((slot is not None and stan.get("zloto_podsum") != f"{dzis} {slot}") or os.environ.get("RAPORT_TERAZ") == "true") and oferty:
        stan["zloto_podsum"] = f"{dzis} {slot}"
        top = [o for o in sorted(oferty, key=lambda o: o["marza"]) if not ukryte(stan, o["nazwa"], o["url"])][: zc.get("top", 5)]
        linie = [f"📊 Złoto 1–20 g, top {len(top)} najniższych marż\nspot {spot:.2f} zł/g ({time.strftime('%H:%M', pl)})"]
        for n, o in enumerate(top, 1):
            linie.append(f"{n}. {o['marza']:.1f}% · {o['nazwa'][:60]}\n   {o['cena']:.0f} zł ({o['cena']/o['g']:.0f} zł/g czystego) · {o['sklep']}\n   " + odkup_txt(o, "   ") + f"{o['url']}")
        if ZBIORCZE():
            TOP5[:] = linie
        elif cid:
            try: tg("sendMessage", chat_id=cid, text="\n".join(linie), disable_web_page_preview="true")
            except Exception as e: print("telegram:", e, file=sys.stderr)
        print("\n".join(linie))

def raport_rynku(stan, cid):
    rc = CFG.get("raport_rynku", {})
    if not rc.get("wlaczony", True): return
    pl = time.gmtime(time.time() + 3600)
    dzis = time.strftime("%Y-%m-%d", pl)
    slot = max([g for g in sorted(rc.get("godziny", [6, 21])) if pl.tm_hour >= g], default=None)
    if os.environ.get("RAPORT_TERAZ") != "true":
        if slot is None or stan.get("raport_rynku") == f"{dzis} {slot}": return
    import rynek
    tekst = rynek.raport(stan)
    if os.environ.get("RAPORT_TERAZ") != "true":
        stan["raport_rynku"] = f"{dzis} {slot}"
    if ZBIORCZE():
        import html
        czesci = [tekst]
        if stan.get("kolejka_rynek"):
            czesci.append("<b>⚡ Ruchy ceny od ostatniej wiadomości</b>\n" + html.escape("\n".join(stan["kolejka_rynek"])))
        if TOP5:
            czesci.append("<b>🛒 Najlepsze opcje zakupu teraz</b>\n" + html.escape("\n".join(TOP5[1:]) or "brak ofert"))
        kol = sorted(stan.get("kolejka", {}).values(), key=lambda v: v["t"])
        if kol:
            czesci.append(f"<b>🚨 Okazje złapane od ostatniej wiadomości ({len(kol)})</b>\n"
                          + html.escape("\n\n".join(v["tekst"] for v in kol[-8:]))
                          + "\n<i>Aby ukryć ofertę, odpisz: nie interesuje [nazwa]</i>")
        print("\n\n".join(czesci))
        if cid:
            wiad, bufor = [], ""
            for c in czesci:
                if bufor and len(bufor) + len(c) > 3800:
                    wiad.append(bufor); bufor = ""
                bufor = (bufor + "\n\n" + c) if bufor else c[:3800]
            if bufor: wiad.append(bufor)
            for w in wiad:
                try:
                    tg("sendMessage", chat_id=cid, text=w, parse_mode="HTML", disable_web_page_preview="true")
                except Exception as e:
                    print("telegram HTML błąd:", e, getattr(e, "read", lambda: b"")()[:300], file=sys.stderr)
                    zwykly = html.unescape(re.sub(r"<[^>]+>", "", w))
                    tg("sendMessage", chat_id=cid, text=zwykly[:4000], disable_web_page_preview="true")
        stan["kolejka"], stan["kolejka_rynek"] = {}, []
        return
    print(tekst)
    if cid:
        try: tg("sendMessage", chat_id=cid, text=tekst, parse_mode="HTML")
        except Exception as e: print("telegram:", e, file=sys.stderr)

GOLD = r"(?:\bzłot\w*|\bzlot\w*|\bgold\b|\bau\b|\bgoldbarren\b|\bgoldmünze\w*)"
ZLOTO_RX = re.compile(r"(?:sztab\w*|monet\w*|krugerrand|maple ?leaf|filharmonik\w*|philharmoniker|britannia|kangur\w*|kangaroo|bizon|buffalo|eagle|sovereign|barren|münze|muenze|unze|ounce|\boz\b)\W+(?:\w+\W+){0,5}" + GOLD
                      + r"|" + GOLD + r"\W+(?:\w+\W+){0,5}(?:sztab\w*|monet\w*|bar|bars|barren|coin|coins|münze\w*|unze|ounce|oz|krugerrand|sovereign|999\.?9?|24 ?k|24 ?kt)\b"
                      + r"|\bgoldbarren\b|\bgoldmünze|\bkrugerrand\b", re.I)
NIE_ZLOTO = re.compile(r"kerrygold|butter|masło|maslo|goldfish|golden|goldwell|schwarzkopf|gold ?edition|gold ?member|gold ?pass|gold ?card|nespresso|kawa|coffee|ps plus|game ?pass|amex|plated|vergoldet|pozłac|złocon|srebr|silver|silber", re.I)

def slot_zalegly(stan):
    """Czy zaległy jest raport (rynek 6/21, top 5 marż 8/18)."""
    pl = time.gmtime(time.time() + 3600)
    dzis = time.strftime("%Y-%m-%d", pl)
    for klucz, godz in (("raport_rynku", CFG.get("raport_rynku", {}).get("godziny", [6, 21])),
                        ("zloto_podsum", CFG.get("zloto", {}).get("zestawienie_godziny", [8, 18]))):
        slot = max([g for g in godz if pl.tm_hour >= g], default=None)
        if slot is not None and stan.get(klucz) != f"{dzis} {slot}":
            return True
    return False

def main():
    stan = json.load(open(STAN, encoding="utf-8")) if os.path.exists(STAN) else {}
    co_ile = CFG.get("sprawdzaj_co_min", 120) * 60
    if (os.environ.get("RAPORT_TERAZ") != "true" and time.time() - stan.get("ostatni_bieg", 0) < co_ile - 300
            and not slot_zalegly(stan)):
        print("Za wcześnie na kolejne sprawdzenie, czekam.")
        return
    widziane = set(stan.get("widziane", []))
    cid = chat_id(stan) if os.environ.get("TELEGRAM_TOKEN") else None
    if cid:
        odbierz_odpowiedzi(stan, cid)
    kandydaci, pepper_zloto, zloto_promo = [], [], []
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
            if pierwszy_zr or t.get("isExpired"):
                continue
            tytul = t.get("title", "")
            url = (f"https://{zr['host']}/promocje/{t.get('titleSlug')}-{t['threadId']}" if zr["host"] == "www.pepper.pl"
                   else t.get("shareableLink") or f"https://{zr['host']}")
            from zloto_parse import inwestycyjne
            if (ZLOTO_RX.search(tytul) or re.search(r"krugerrand|suweren|sovereign|napoleon ?d.or|goldvreneli", tytul, re.I)) and not NIE_ZLOTO.search(tytul) and inwestycyjne(tytul):
                from zloto_parse import czyste
                w = czyste(tytul); c = float(t.get("price") or 0) * zr["kurs_pln"]
                if w and 0.9 <= w <= 21 and c > 0:
                    pepper_zloto.append({"sklep": zr["nazwa"], "url": url, "nazwa": tytul, "g": w, "cena": c})
                # każda promocja na złoto z portali: powiadomienie (z marżą, jeśli da się policzyć)
                if not ukryte(stan, tytul, url):
                    zloto_promo.append({"t": t, "zr": zr, "url": url, "g": w, "cena_pln": c})
            if not CFG.get("bledy_cenowe_wlaczone", True):
                continue
            ok, rabat, c, s, powod = ocen_kodem(t, zr["kurs_pln"])
            if ok and not ukryte(stan, tytul, url):
                kandydaci.append({"t": t, "zr": zr, "rabat": rabat, "cena_pln": c, "stara_pln": s, "powod": powod, "url": url})
    print(f"kandydatów: {len(kandydaci)}")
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
        linie.append(k["url"])
        wyslij(stan, cid, "\n".join(linie), k["url"], t.get("title", ""))
    spot_g = None
    for z in zloto_promo:
        t, zr = z["t"], z["zr"]
        if spot_g is None:
            try:
                import zloto as Z; spot_g = Z.spot_pln_g()[0]
            except Exception: spot_g = 0
        cena = float(t.get("price") or 0); stara = float(t.get("nextBestPrice") or 0)
        sklep = (t.get("merchant") or {}).get("merchantName") or t.get("linkHost") or "?"
        linie = [f"🥇 Promocja na złoto ({zr['nazwa']})", t.get("title", ""),
                 f"💰 {cena:.2f} {zr['waluta']}" + (f" (≈{z['cena_pln']:.0f} zł)" if zr["kurs_pln"] != 1 else "") + (f" zamiast {stara:.2f} {zr['waluta']}" if stara else "")]
        if z["g"] and spot_g and z["cena_pln"]:
            from zloto_parse import wsp_odkupu
            wsp = wsp_odkupu(t.get("title", ""))
            m = 100 * (z["cena_pln"] / (z["g"] * spot_g * wsp) - 1)
            if m < -20:
                print("pomijam nierealną marżę", m, t.get("title")); continue
            linie.append(f"📈 marża ok. {m:.1f}% ponad spot ({z['g']:g} g czystego złota, spot {spot_g:.2f} zł/g"
                         + (f", skup płaci ok. {100*wsp:.0f}% wartości złota przy tej próbie" if wsp < 1 else "") + ")")
        linie.append(f"🏬 {sklep} · 🌡 {round(t.get('temperature') or 0)}°")
        if zr["kurs_pln"] != 1:
            linie.append("Uwaga: zagranica, sprawdź wysyłkę do PL i ewentualne cło/VAT.")
        linie.append(z["url"])
        wyslij(stan, cid, "\n".join(linie), z["url"], t.get("title", ""))
    try:
        zloto(stan, cid, pepper_zloto)
    except Exception as e:
        print("złoto: błąd", e, file=sys.stderr)
    try:
        raport_rynku(stan, cid)
    except Exception as e:
        print("raport rynku: błąd", e, file=sys.stderr)
    stan["widziane"] = sorted(widziane)[-6000:]
    stan["ostatni_bieg"] = int(time.time())
    json.dump(stan, open(STAN, "w", encoding="utf-8"), ensure_ascii=False, indent=0)

if __name__ == "__main__":
    main()
