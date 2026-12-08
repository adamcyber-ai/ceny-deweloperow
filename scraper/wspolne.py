"""Wspólne funkcje: pobieranie z dane.gov.pl, czytanie plików cenowych, mapowanie kolumn."""
import csv
import io
import json
import math
import re
import time
import unicodedata
import datetime as dt
from pathlib import Path

import pandas as pd
import requests
import yaml

API = "https://api.dane.gov.pl/1.4"
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
S = requests.Session()
S.headers["User-Agent"] = "analiza-konkurencji-deweloperow/1.0 (+github actions)"


def config():
    return yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


def norm(s):
    """małe litery, bez polskich znaków, pojedyncze spacje"""
    s = str(s or "").replace("ł", "l").replace("Ł", "L")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = s.replace("m²", "m2").replace("_", " ")
    return re.sub(r"\s+", " ", s).strip()


def word_in(word, text):
    return re.search(r"(?<![a-z0-9])" + re.escape(norm(word)) + r"(?![a-z0-9])", norm(text)) is not None


def fetch(url, binary=False, tries=4):
    last = None
    for i in range(tries):
        try:
            r = S.get(url, timeout=60, allow_redirects=True)
            if r.status_code == 200:
                return r.content if binary else r.json()
            last = f"HTTP {r.status_code}"
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(4 * (i + 1))
                continue
            break
        except (requests.ConnectionError, requests.Timeout, ValueError) as e:
            last = repr(e)
            time.sleep(4 * (i + 1))
    raise RuntimeError(f"{last} {url}")


# ---------- pliki zbioru ----------
def res_date(a):
    m = re.search(r"(20\d\d-\d\d-\d\d)", a.get("title", "") or "")
    for v in ([m.group(1)] if m else []) + [a.get("data_date"), a.get("created"), a.get("modified")]:
        if v:
            try:
                return dt.date.fromisoformat(str(v)[:10])
            except ValueError:
                pass
    return None


def list_files(ds_id, n=80):
    js = fetch(f"{API}/datasets/{ds_id}/resources?sort=-created&per_page={n}")
    out = []
    for it in js.get("data", []):
        a = it.get("attributes", {})
        d = res_date(a)
        if d:
            out.append((d, str(it["id"]), a))
    out.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return out


def pick_files(ds_id):
    """najnowszy plik, plik sprzed >=7 dni i sprzed >=28 dni"""
    files = list_files(ds_id)
    if not files:
        return None, None, None
    cur = files[0]
    week = next((f for f in files if f[0] <= cur[0] - dt.timedelta(days=7)), None)
    month = next((f for f in files if f[0] <= cur[0] - dt.timedelta(days=28)), None)
    return cur, week, month


def download(rid, a):
    urls = [f"https://api.dane.gov.pl/resources/{rid}/file"]
    for k in ("file_url", "download_url", "link"):
        if a.get(k) and a[k] not in urls:
            urls.append(a[k])
    err = None
    for u in urls:
        try:
            return fetch(u, binary=True)
        except Exception as e:  # noqa: BLE001
            err = e
    raise RuntimeError(f"pobieranie zasobu {rid}: {err}")


# ---------- czytanie pliku ----------
KEYS = ["cena", "powierzchn", "lokal", "numer", "nr ", "rodzaj", "m2"]


def _is_scalar(v):
    return not isinstance(v, (dict, list))


def _has_price(d):
    return any(("cena" in norm(k) or "price" in norm(k)) and _is_scalar(v) and str(v).strip() for k, v in d.items())


def _rows(o, ctx=None):
    """Spłaszcza zagnieżdżony JSON/XML: zwraca słowniki z ceną + kontekst z poziomów wyżej
    (np. nazwa i adres inwestycji, dane spółki)."""
    ctx = dict(ctx or {})
    if isinstance(o, list):
        out = []
        for x in o:
            out += _rows(x, ctx)
        return out
    if not isinstance(o, dict):
        return []
    scal = {k: v for k, v in o.items() if _is_scalar(v)}
    if _has_price(scal):
        row = {**ctx, **scal}
        for k, v in o.items():  # jednopoziomowe słowniki wewnątrz lokalu (np. adres)
            if isinstance(v, dict):
                row.update({f"{k} {kk}": vv for kk, vv in v.items() if _is_scalar(vv)})
        return [row]
    ctx.update(scal)
    for k, v in o.items():
        if isinstance(v, dict) and not any(isinstance(x, (dict, list)) for x in v.values()) and not _has_price(v):
            ctx.update({f"{k} {kk}": vv for kk, vv in v.items()})
    out = []
    for k, v in o.items():
        if isinstance(v, list) or (isinstance(v, dict) and (_has_price(v) or any(isinstance(x, (dict, list)) for x in v.values()))):
            out += _rows(v, {**ctx, "__parent": k})
    return out


def _xml_obj(el):
    kids = list(el)
    if not kids:
        return (el.text or "").strip()
    d = {}
    for c in kids:
        tag = str(c.tag).split("}")[-1]
        v = _xml_obj(c)
        if tag in d:
            d[tag] = d[tag] if isinstance(d[tag], list) else [d[tag]]
            d[tag].append(v)
        else:
            d[tag] = v
    return d


def _frame_from_obj(obj):
    rows = _rows(obj)
    if not rows:
        raise RuntimeError("w pliku nie znaleziono lokali z ceną")
    df = pd.DataFrame(rows).astype(str).drop(columns=["__parent"], errors="ignore")
    df.columns = [norm(c) for c in df.columns]
    return df.loc[:, ~df.columns.duplicated()]


def to_frame(raw):
    if raw[:3] == b"\xef\xbb\xbf":
        raw = raw[3:]
    head = raw[:400].lstrip()
    if raw[:2] == b"PK":
        return set_header(pd.read_excel(io.BytesIO(raw), header=None, dtype=str))
    if raw[:4] == b"\xd0\xcf\x11\xe0":  # stary Excel .xls
        return set_header(pd.read_excel(io.BytesIO(raw), header=None, dtype=str, engine="xlrd"))
    if head[:1] in (b"{", b"["):
        return _frame_from_obj(json.loads(raw.decode("utf-8")))
    if head[:1] == b"<":
        if head[:15].lower().startswith((b"<!doctype", b"<html")):
            raise RuntimeError("zamiast pliku z danymi jest strona HTML")
        from lxml import etree
        root = etree.fromstring(raw, parser=etree.XMLParser(recover=True, huge_tree=True))
        return _frame_from_obj({str(root.tag).split("}")[-1]: _xml_obj(root)})
    txt = ""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff") or raw[:200].count(b"\x00") > 20:
        try:
            raw = raw.decode("utf-16").encode("utf-8")
        except UnicodeDecodeError:
            pass
    for enc in ("utf-8-sig", "cp1250", "latin2"):
        try:
            txt = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    lines = [ln for ln in txt.splitlines()[:30] if ln.strip()]
    head_line = next((ln for ln in lines if "cena" in ln.lower()), lines[0] if lines else "")
    sep = max([",", ";", "\t", "|"], key=head_line.count)
    rows = list(csv.reader(io.StringIO(txt, newline=""), delimiter=sep))
    width = max((len(r) for r in rows), default=0)
    df = pd.DataFrame([r + [""] * (width - len(r)) for r in rows], dtype=str)
    return set_header(df)


def set_header(df):
    if df.empty:
        raise RuntimeError("pusty plik")
    if df.shape[1] <= 2:  # cały wiersz w jednej komórce, np. "id;typ;numer;cena"
        first = " ".join(str(x) for x in df.iloc[: min(15, len(df))].values.ravel())
        for sep in (";", "\t", "|"):
            if first.count(sep) >= 3:
                parts = [str(x).split(sep) for x in df.iloc[:, 0].tolist()]
                width = max(len(p) for p in parts)
                df = pd.DataFrame([p + [""] * (width - len(p)) for p in parts], dtype=str)
                break
    best, best_i = -1, 0
    for i in range(min(15, len(df))):
        row = " | ".join(norm(x) for x in df.iloc[i].tolist())
        score = sum(k in row for k in KEYS)
        if score > best:
            best, best_i = score, i
    cols = [norm(x) or f"kol{j}" for j, x in enumerate(df.iloc[best_i].tolist())]
    seen = {}
    for j, c in enumerate(cols):
        if c in seen:
            seen[c] += 1
            cols[j] = f"{c} #{seen[c]}"
        else:
            seen[c] = 0
    out = df.iloc[best_i + 1:].copy()
    out.columns = cols
    return out.reset_index(drop=True)


BAD = ["pomieszcz", "przynalez", "postoj", "garaz", "komork", "dzialk", "ogrod", "taras",
       "balkon", "prawa", "rabat", "promoc", "inne swiadcz", "swiadczen", "data", "od kiedy",
       "obowiaz", "waznosc", "ksieg"]
PPM2 = re.compile(r"cena\s*(za\s*)?(1\s*)?(m\s?2|metr\w*\s*kw)")


def pick(cols, need, avoid=(), prefer=()):
    cands = [c for c in cols if all(any(n in c for n in alt) for alt in need)
             and not any(b in c for b in avoid)]
    for p in prefer:
        hit = [c for c in cands if p in c]
        if hit:
            return hit[0]
    return cands[0] if cands else None


def loc_col(cols, word):
    """kolumna lokalizacji INWESTYCJI (nie siedziby, nie biura sprzedazy)"""
    cs = [c for c in cols if word in c and "siedzib" not in c and "sprzedaz" not in c]
    for k in ("przedsiew", "inwest", "nieruch"):
        hit = [c for c in cs if k in c]
        if hit:
            return hit[0]
    return cs[-1] if cs else None


def map_columns(cols):
    """mapowanie kolumn; "kwota" traktujemy jak "cena" (np. "kwota za m2")"""
    alias = {c.replace("kwota", "cena"): c for c in cols}
    m = _map_columns(list(alias))
    return {k: (alias.get(v, v) if v else v) for k, v in m.items()}


def _map_columns(cols):
    m = {}
    m["ppm2"] = next((c for c in cols if PPM2.search(c) and not any(b in c for b in BAD + ["czesc"])), None) \
        or pick(cols, [["cena"], ["m2", "m 2", "metr"]], BAD + ["czesc"], ["mieszk", "lokal", "dom"])
    tot = [c for c in cols if "cena" in c and not PPM2.search(c)
           and not any(x in c for x in BAD + ["czesci nieruch", "cena czesci"])]
    m["total"] = next((c for k in ("iloczyn", "mieszk", "lokal", "dom") for c in tot if k in c), tot[0] if tot else None)
    m["area"] = pick(cols, [["powierzchn"]], ["dzialk", "pomieszcz", "przynalez", "postoj", "ogrod", "taras",
                     "balkon", "garaz", "komork", "cena", "czesc"], ["uzytk"])
    m["unit"] = pick(cols, [["nr", "numer", "identyfikator", "oznaczen"], ["lokal", "dom", "nieruch", "mieszk"]],
                     ["budynk", "ulic", "kondygn", "ksieg", "krs", "nip", "regon", "telefon", "lokaliz",
                      "sprzedaz", "czesc", "siedzib", "kod", "adresu"], ["lokal", "mieszk", "dom"])
    m["type"] = pick(cols, [["rodzaj", "typ"]], ["budynk", "dzialk", "formy", "prawn", "pomieszcz", "przynalez",
                     "czesc"], ["nieruch", "lokal"])
    m["woj"] = loc_col(cols, "wojewod")
    m["gmina"] = loc_col(cols, "gmin")
    m["miejsc"] = loc_col(cols, "miejscow")
    m["ulica"] = loc_col(cols, "ulic")
    m["inw"] = pick(cols, [["nazwa"], ["inwest", "przedsiew", "zadani", "osiedl"]], ["dewelop"])
    m["firma"] = pick(cols, [["nazwa", "firma"]], ["inwest", "przedsiew", "zadani", "osiedl"], ["dewelop"])
    m["od"] = pick(cols, [["data", "od kiedy"], ["cen"]], ["koniec", "do kiedy", "waznosc do", "czesc"],
                   ["m2", "m 2", "obowiaz"])
    m["prospekt"] = pick(cols, [["strony internetowej", "www", "prospekt"]], ["siedzib"], ["prospekt"])
    # pliki z angielskimi nagłówkami (np. building; unit; area; price_total)
    eng = {"ppm2": ["price m2", "price per m2", "pricem2"], "total": ["price total", "total price", "price"],
           "area": ["area", "area m2", "usable area", "surface", "powierzchnia"],
           "type": ["type", "kind"], "inw": ["investment", "project", "building"],
           "firma": ["spolka realizujaca nazwa", "name", "developer"],
           "unit": ["numer", "kod lokalu", "nr", "unit"]}
    for k, names in eng.items():
        if not m.get(k):
            m[k] = next((c for n in names for c in cols if c == n), None)
    m["pokoje"] = next((c for c in cols if c in ("rooms", "liczba pokoi", "pokoje", "ilosc pokoi")
                        or ("pokoi" in c and "cena" not in c)), None)
    m["status"] = next((c for c in cols if c in ("status", "dostepnosc", "status lokalu", "availability")), None)
    m["adres"] = next((c for c in cols if "adres" in c and any(k in c for k in ("inwest", "przedsiew", "lokalu", "nieruch"))
                       and not any(k in c for k in ("siedzib", "poczty", "email", "strony", "url", "sprzedaz"))), None) \
        or next((c for c in cols if c == "address"), None)
    return m


def num(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    s = re.sub(r"[^\d,.\-]", "", str(v).replace("\xa0", "").replace(" ", ""))
    if not s or s in "-.,":
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", s) else s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def kind(v, fallback):
    t = norm(v)
    if "dom" in t or "blizni" in t or "szereg" in t:
        return "Dom"
    if "mieszk" in t or "lokal" in t or "apart" in t:
        return "Mieszkanie"
    return fallback


EMPTY = ("", "nan", "x", "-", "none", "brak")


def clean(v):
    v = str(v if v is not None else "").strip()
    return "" if v.lower() in EMPTY else v


def units(df, ds_title=""):
    """Zwraca (lista lokali, mapowanie kolumn). Bierze aktualną cenę każdego lokalu
    (pliki bywają z historią cen) i nadaje sztuczne numery, gdy deweloper ich nie podaje."""
    cols = list(df.columns)
    m = map_columns(cols)
    if not m["ppm2"] and not (m["total"] and m["area"]):
        raise RuntimeError("brak kolumny ceny za m2 (nagłówki: " + "; ".join(cols[:40]) + ")")
    fallback = "Dom" if re.search(r"\bdom|blizni|szereg", norm(ds_title)) else "Mieszkanie"
    rows = []
    for _, r in df.iterrows():
        g = lambda k: (r.get(m[k]) if m.get(k) else None)  # noqa: E731
        ppm2, total, area = num(g("ppm2")), num(g("total")), num(g("area"))
        if area is None and ppm2 and total:
            area = round(total / ppm2, 2)
        if ppm2 is None and total and area:
            ppm2 = total / area
        if not ppm2 or not area or not (1500 <= ppm2 <= 80000) or not (10 <= area <= 1500):
            continue
        if re.search(r"sprzedan|sold|zarezerw|reserved|umowa", norm(g("status") or "")):
            continue
        unit = clean(g("unit"))
        rows.append({
            "firma": clean(g("firma")), "woj": clean(g("woj")), "gmina": clean(g("gmina")),
            "miejsc": clean(g("miejsc")), "ulica": clean(g("ulica")), "inw": clean(g("inw")),
            "unit": unit, "syn": not unit, "typ": kind(g("type") or "", fallback),
            "area": round(area, 2), "ppm2": round(ppm2, 2), "total": round(total, 2) if total else None,
            "od": clean(g("od")), "prospekt": clean(g("prospekt")), "pokoje": clean(g("pokoje")),
            "adres": clean(g("adres")),
        })
        if not rows[-1]["miejsc"] and rows[-1]["adres"]:  # tylko adres tekstem: "Gruszczyn, ul. X 5"
            parts = [p.strip() for p in re.split(r",", rows[-1]["adres"]) if p.strip()]
            town = next((p for p in parts if not re.match(r"^(ul\.?|al\.?|os\.?|\d)", p, re.I)), "")
            rows[-1]["miejsc"] = re.sub(r"^\d{2}-\d{3}\s*", "", town)
            rows[-1]["ulica"] = next((p for p in parts if re.match(r"^(ul\.?|al\.?|os\.?)", p, re.I)), "")
    best = {}
    for r in (r for r in rows if not r["syn"]):
        k = (r["miejsc"], r["ulica"], r["unit"])
        if k not in best or r["od"] >= best[k]["od"]:
            best[k] = r
    out = list(best.values())
    groups = {}
    for r in (r for r in rows if r["syn"]):
        groups.setdefault((r["miejsc"], r["ulica"], r["area"]), []).append(r)
    for (_, _, area), g in groups.items():
        for i, r in enumerate(sorted(g, key=lambda x: x["ppm2"]), 1):
            r["unit"] = f"bez nr: {area:.2f} m² #{i}"
            out.append(r)
    return out, m


def area_of(u, obszary):
    """id obszaru dla lokalu albo None"""
    g, mi, ul = norm(u["gmina"]), norm(u["miejsc"]), norm(u["ulica"])
    adres = norm(u.get("adres", ""))
    for o in obszary:
        if g and g in {norm(x) for x in o.get("gminy", [])}:
            return o["id"]
        if mi and mi in {norm(x) for x in o.get("miejscowosci", [])}:
            return o["id"]
        for rule in o.get("ulice", []) or []:
            town, _, street = rule.partition("|")
            if mi == norm(town) and norm(street) in ul:
                return o["id"]
        if adres and not mi and any(word_in(x, adres) for x in o.get("miejscowosci", [])):
            return o["id"]
    return None


def brand(name, marki):
    for word, nice in (marki or {}).items():
        if word_in(word, name):
            return nice
    s = re.sub(r"(sp\.?\s*z\s*ograniczon[aą] odpowiedzialno[sś]ci[aą]|sp\.?\s*komandytowa|sp\.?\s*z\s*o\.?\s*o\.?|sp\.?\s*zo\.?\s*o\.?|sp[oó][lł]ka z ograniczon[aą] odpowiedzialno[sś]ci[aą]|"
               r"sp\.?\s*k\.?(?![a-z])|sp\.?\s*j\.?(?![a-z])|s\.?\s*a\.?(?![a-z])|sp[oó][lł]ka (komandytowa|jawna|akcyjna))",
               "", name, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" .,-") or name
    return s.title() if s.isupper() and len(s) > 4 else s


def short_unit(unit):
    return re.sub(r"_[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F-]+$", "", str(unit))


def street_core(ulica):
    """'ul. Łąkowa dz. 33/14 (strona lewa)' -> 'lakowa'; 'Mikołaja Kopernika' -> 'kopernika'"""
    s = norm(ulica)
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"\b(ul|al|os|dz|dzialk[ai]?|ew|nr|strona|lewa|prawa|lok|bud|budynek)\b\.?", " ", s)
    s = re.sub(r"[\d/\-.]+", " ", s)
    words = [w for w in re.split(r"[\s,;]+", s) if len(w) > 2]
    return words[-1] if words else ""


def alnum(s):
    return re.sub(r"[^a-z0-9]", "", norm(s))


def inv_key(firma, miejsc, ulica, marki=None):
    """klucz inwestycji: deweloper (marka) | miejscowość | główny człon ulicy"""
    return f"{alnum(brand(firma, marki))}|{alnum(miejsc)}|{street_core(ulica)}"
