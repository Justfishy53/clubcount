#!/usr/bin/env python3
"""Kogub ühekordsed koormad ja tellimused, mis sobivad B- või BE-kategooriale, faili too/leiud.json.

Allikad: hange.ee (aktiivsed hanked), soov.ee (otsimiskuulutused) ning CV Keskus ja cv.ee (firmad, kes otsivad
praegu B-kategooria juhti: neile saab pakkuda asendust). Ainult Pythoni standardteek.
Clicktransi siin ei ole: nad blokeerivad automaatse lugemise.
Kui üks allikas ei vasta, jäävad selle vanad leiud alles.
"""
import html
import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "too" / "leiud.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; tood-bot/1.0)", "Accept-Language": "et"}
NYYD = datetime.now(timezone.utc)

VEDU = re.compile(r"\bkuller|kulleri|kaubik|kojuved|kaubaved|transport|kolimi|vedaja|→", re.I)
VIDEO = re.compile(r"videograaf|videotegija|sisulooja|shorts|reels|tiktok|tootevideo|reklaamvideo|videomontaaž", re.I)
# B-kategooria autoga ei saa: veoautod, haagised; "Kullerkupu" on lasteaed
EI = re.compile(r"kullerkup|poolhaagis|veoauto|kallur|kraana|autorong|\b(?:C1?|CE|C1E|D1?)[ -]?kategooria|bussijuht|jäätme", re.I)


def lae(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
        return r.read().decode("utf-8", "ignore")


def tekst(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<(script|style|svg).*?</\1>|<[^>]+>", " ", t, flags=re.S))).strip()


def hange():
    leiud = []
    for leht in range(1, 5):
        t = lae(f"https://www.hange.ee/hanked/?filter=all-active&page={leht}")
        read = re.findall(r'<a class="border-link" href="(https://www\.hange\.ee/(\d+)/[^"]+)">(.*?)</a>(.*?)</tr>', t, re.S)
        if leht == 1 and not read:
            raise RuntimeError("hange.ee leht on muutunud")
        for link, nr, nimi, muu in read:
            nimi, muu = tekst(nimi), tekst(muu)
            teenus = "vedu" if VEDU.search(nimi) else "shorts" if VIDEO.search(nimi) else ""
            if not teenus:
                continue
            sisu = tekst(lae(link))
            m = re.search(r"Töö sisu (.*?) Pildid, video ja failid", sisu)
            mida = m[1] if m else ""
            if EI.search(nimi + " " + mida):
                continue
            koht = re.search(r"Asukoht: (.*?)\. Hanke etapp", muu)
            lopp = re.search(r"kuni (\d\d\.\d\d\.\d{4})", muu)
            leiud.append(dict(id=f"hange:{nr}", teenus=teenus, tyyp="hange", allikas="hange.ee", pealkiri=nimi, mida=mida[:600], koht=koht[1] if koht else "", lopp=lopp[1] if lopp else "", link=link))
    return leiud


def soov():
    """soov.ee kolimise ja transpordi kuulutused, kus keegi ise vedajat otsib (mitte teiste vedajate reklaamid)."""
    t = lae("https://soov.ee/551-kolimine-transport/listings.html")
    leiud = []
    for link, sisu in re.findall(r'<a[^>]+href="(https://soov\.ee/\d+[^"]*|/\d+[^"]*)"[^>]*>(.*?)</a>', t, re.S):
        x = tekst(sisu)
        if not re.match(r"(otsin|soovin|vajan)", x, re.I) or not VEDU.search(x) or EI.search(x):
            continue
        nr = re.search(r"\d+", link.replace("soov.ee", ""))
        leiud.append(dict(id=f"soov:{nr[0]}", teenus="vedu", tyyp="hange", allikas="soov.ee", pealkiri=x[:90], mida="", koht="", lopp="", link=link if link.startswith("http") else "https://soov.ee" + link))
    return leiud


# Firmad, kelle kuulutuses kontakti pole (nende enda kodulehelt)
KONTAKT = {"verde fresh": "tellimine@verdefresh.ee", "fillenergi": "transport@fillenergi.ee", "ad baltic": "info@adbaltic.ee", "wisetrans": "info@wisetrans.ee", "dunven": "info@dunven.ee",
           "vado filters": "hello@vado.ee", "mööbliait": "tallinn@moobliait.ee", "moobliait": "tallinn@moobliait.ee", "eesti post": "info@omniva.ee"}
LINNAD = r"Tallinn|Harjumaa|Tartu|Pärnu|Narva|Rakvere|Viljandi|Võru|Valga|Haapsalu|Kuressaare|Saaremaa|Paide|Jõhvi|Rapla|Põlva|Jõgeva|Lääne-Virumaa|Ida-Virumaa"
EI_ASENDUS = re.compile(r"\b(?:C|CE|C1|C1E)\s?(?:-|ja|või|kat)|CE-kat|veoauto|tõstuki|metsa|buss|jäätme|kullerkup", re.I)


def voti(f):
    return re.sub(r"\b(oü|as|aktsiaselts)\b|[^\w\s-]", "", f.lower()).strip()


def asendused():
    """Firmad, kes otsivad praegu B-kategooria juhti või kullerit: neile saab pakkuda asendust ja üksikuid päevi. Üks kaart firma kohta."""
    kuul = []
    ind = lae("https://www.cvkeskus.ee/sitemap-listings-index-et.xml")
    m = re.search(r"https://www\.cvkeskus\.ee/sitemap-listings-transport[^<]*et\.xml", ind)
    urlid = [u for u in re.findall(r"<loc>(.*?)</loc>", lae(m[0])) if re.search(r"kuller|kaubik|b-kat|autojuht", u)] if m else []
    for u in urlid[:60]:
        if re.search(r"/(ce?-|veoauto)|-ce-|c-kat|tostuki|metsa", u):
            continue
        t = lae(u)
        h, ti = re.search(r"<h1[^>]*>(.*?)</h1>", t, re.S), re.search(r"<title>CV Keskus tööpakkumine (.*?)</title>", t, re.S)
        if not h or not ti:
            continue
        nimi, d = tekst(h[1]), re.search(r'name="description" content="([^"]*)', t)
        firma = tekst(ti[1]).split(nimi)[0].strip(" ,-")
        if not firma or firma == tekst(ti[1]):
            firma = re.sub(r"-\d+$", "", u.rsplit("/", 1)[1]).split("-")[-1].capitalize()
        if firma == "Omniva":
            firma = "Eesti Post AS / Omniva"
        x = tekst(t[t.index("<h1"):])
        sisu = re.sub(r"\s*Alustamine kohe\s*", " Alustamine kohe. ", x[len(nimi):len(nimi) + 2600], count=1)
        if EI_ASENDUS.search(nimi) or not re.search(r"\bB[- ]?kategooria|B-kat|kaubik|kuller", nimi + sisu, re.I) or re.search(r"C-kategooria|CE-kategooria", sisu):
            continue
        tasu = re.match(r"([\d.,-]+) Eur/(kuus|tunnis)", html.unescape(d[1])) if d else None
        kp = re.search(r"(20\d\d-\d\d-\d\d)", ti[1])
        kuul.append(dict(firma=firma, nimi=nimi, sisu=re.sub(r"^[,\s]*20\d\d-\d\d-\d\d[\s.]*(Alustamine kohe\. )?", lambda m: m[1] or "", sisu), tasu=f"{tasu[1].replace('-', '–')} € {'kuus' if tasu[2] == 'kuus' else 'tunnis'}" if tasu else "", link=u, kuup=kp[1] if kp else NYYD.date().isoformat(), email=""))
    for sona in ("kuller", "kaubik"):
        t = lae("https://www.cv.ee/et/search?limit=50&offset=0&keywords%5B0%5D=" + sona)
        m = re.search(r'__NEXT_DATA__"[^>]*>(.*?)</script>', t, re.S)
        listid = []

        def otsi(o):
            if isinstance(o, dict):
                if isinstance(o.get("vacancies"), list):
                    listid.append(o["vacancies"])
                for v in o.values():
                    otsi(v)
            elif isinstance(o, list):
                for v in o:
                    otsi(v)

        otsi(json.loads(m[1]) if m else {})
        for v in max(listid, key=len) if listid else []:
            nimi, firma, sisu = v.get("positionTitle") or "", v.get("employerName") or "", tekst(v.get("positionContent") or "")
            if not VEDU.search(nimi) or EI_ASENDUS.search(nimi) or any(k["link"].endswith(str(v["id"])) for k in kuul):
                continue
            if firma.startswith("Töötukassa"):
                m2 = re.search(r"((?:[A-ZÕÄÖÜ][\w.&-]*\s){1,4}(?:OÜ|AS))\b|\b((?:OÜ|AS)\s[A-ZÕÄÖÜ][\w&-]+)", sisu)
                if m2:
                    firma = re.sub(r"^(?:(?:Kuller|Autojuht|Kaubikujuht|Tartus|Pärnus|\w+nas|\w+maal)\s+)+", "", (m2[1] or m2[2]).strip())
            link = f"https://www.cv.ee/et/vacancy/{v['id']}"
            meilid = [e for e in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", lae(link)) if not re.search(r"cv\.ee|cv\.lv|cvonline|bongo|sentry", e)]
            a, b = v.get("salaryFrom"), v.get("salaryTo")
            tasu = f"{a or b:g} € {'tunnis' if v.get('hourlySalary') else 'kuus'}".replace(".", ",") if a or b else ""
            kuul.append(dict(firma=firma, nimi=nimi, sisu=sisu, tasu=tasu, link=link, kuup=(v.get("renewedDate") or v["publishDate"])[:10], email=meilid[0] if meilid else ""))
    G = {}
    for k in sorted(kuul, key=lambda k: k["kuup"], reverse=True):
        G.setdefault(voti(k["firma"]), []).append(k)
    leiud = []
    for v, L in G.items():
        k, kohad = L[0], []
        for z in L:
            for q in re.findall(LINNAD, z["nimi"] + " " + z["sisu"][:700]):
                if q not in kohad:
                    kohad.append(q)
        # avalikku faili ainult firma üldaadress, mitte töötaja isiklik e-post
        meil = next((z["email"] for z in L if re.match(r"(info|office|transport|sales|tellimi|kontakt|hello|logistika|kuller|myyk|muuk|too|cv|personal|hr)[\w.-]*@(?!gmail|yahoo|hotmail|mail\.ee)", z["email"])), "") or next((e for f, e in KONTAKT.items() if f in v), "")
        kohe = any(re.search(r"alustamine kohe|kohe tööle|asap", z["sisu"][:900], re.I) for z in L)
        leiud.append(dict(id="as:" + re.sub(r"\W+", "-", v)[:50], teenus="vedu", tyyp="asendus", allikas="cv.ee" if "cv.ee" in k["link"] else "CV Keskus", pealkiri=k["firma"], roll=k["nimi"], mida=re.sub(r"^.{0,220}?(?:aegub \d+ päeva? ?\w* pärast\.?|Leidsid aegunud tööpakkumise\?)\s*", "", re.sub(r"^.{0,500}?Jaga X-is\s*(?:Töö kirjeldus\s*)?", "", k["sisu"].replace("Alustamine kohe. ", "", 1)))[:420].rsplit(" ", 1)[0] + "…",
                          koht=", ".join(kohad[:3]), tasu=k["tasu"], kohe=kohe, pikk=any(re.search(r"rahvusvahel|välisma|euroopa|soome|rootsi|saksama", z["nimi"] + z["sisu"][:900], re.I) for z in L), mitu=len(L), email=meil, link=k["link"], leitud=k["kuup"] + "T08:00:00+02:00"))
    return leiud


def hoia_arkvel():
    """Supabase paneb kasutamata tasuta projekti nädalaga pausile; üks päring mitu korda päevas hoiab selle töös."""
    m = re.search(r"url: '(https://[^']+)', key: '([^']+)'", (ROOT / "too" / "index.html").read_text("utf-8"))
    q = urllib.request.Request(m[1] + "/rest/v1/rpc/too_loe", data=b'{"p_voti":""}', headers={"apikey": m[2], "Content-Type": "application/json"})
    with urllib.request.urlopen(q, timeout=20) as r:
        print("andmebaas ärkvel:", r.status)


def main():
    vana = json.loads(OUT.read_text("utf-8"))["leiud"] if OUT.exists() else []
    enne = {x["id"]: x for x in vana}
    koik = []
    for nimi, f in (("hange.ee", hange), ("soov.ee", soov), ("asendused", asendused)):
        try:
            uued = f()
            print(f"{nimi}: {len(uued)} sobivat")
        except Exception as e:  # noqa: BLE001 - üks katkine allikas ei tohi teist peatada
            uued = [x for x in vana if x["allikas"] == nimi or nimi == "asendused" and x.get("tyyp") == "asendus"]
            print(f"{nimi}: viga ({e}), jätan vanad {len(uued)}", file=sys.stderr)
        koik += uued
    for x in koik:
        x.setdefault("leitud", enne.get(x["id"], {}).get("leitud") or NYYD.isoformat(timespec="seconds"))
    koik.sort(key=lambda x: x["leitud"], reverse=True)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"leiud": koik}, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
    try:
        hoia_arkvel()
    except Exception as e:  # noqa: BLE001
        print(f"andmebaas ei vasta: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
