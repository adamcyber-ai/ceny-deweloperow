"""Cotygodniowy pomiar cen.

Dla każdego zbioru z data/zbiory.json bierze z dane.gov.pl:
  - najnowszy cennik,
  - cennik sprzed >= 7 dni (zmiana tygodniowa),
  - cennik sprzed >= 28 dni (zmiana miesięczna),
łączy lokale w inwestycje (spółka + miejscowość + ulica), dokleja dane ręczne
z dane_reczne/standard.xlsx i zapisuje:
  data/latest.json            – dane dla strony
  data/trend.json             – mediana ceny za m² każdej inwestycji w kolejnych tygodniach
  data/raporty/<obszar>.xlsx  – raport w układzie arkusza "analiza konkurencji"
  data/raporty/<obszar>_lokale.csv
  data/raport.txt             – log
"""
import datetime as dt
import json
import statistics as st
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import warnings

import pandas as pd

import wspolne as W

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")
import raport_xlsx

LOG = []


def log(*a):
    s = " ".join(str(x) for x in a)
    LOG.append(s)
    print(s, flush=True)


def need_discovery(cfg):
    p = W.DATA / "zbiory.json"
    if not p.exists():
        return True
    d = json.loads(p.read_text(encoding="utf-8"))
    age = (dt.date.today() - dt.date.fromisoformat(d["zaktualizowano"])).days
    return age >= cfg["wyszukiwanie"].get("odswiez_co_dni", 28)


def load_dataset(ds, obszary, today):
    cur, week, month = W.pick_files(ds["id"])
    if not cur:
        return ds, None, "brak plików"
    if (today - cur[0]).days > 21:
        return ds, None, f"nieaktywny (ostatni plik {cur[0]})"
    out = {}
    for label, f in (("teraz", cur), ("tydzien", week), ("miesiac", month)):
        if not f:
            out[label] = None
            continue
        try:
            rows, _ = W.units(W.to_frame(W.download(f[1], f[2])), ds["tytul"])
        except Exception as e:  # noqa: BLE001
            if label == "teraz":
                raise
            log(f"  ! {ds['id']} plik {label}: {str(e)[:150]}")
            out[label] = None
            continue
        sel = []
        for u in rows:
            a = W.area_of(u, obszary)
            if a:
                u.update(obszar=a, ds=ds["id"], data=f[0].isoformat(), firma=u["firma"] or ds["wystawca"].title())
                sel.append(u)
        out[label] = sel
    return ds, out, "ok"


def stats(units):
    if not units:
        return None
    m2 = [u["ppm2"] for u in units]
    tot = [u["total"] or u["ppm2"] * u["area"] for u in units]
    return {"n": len(units), "pow_min": min(u["area"] for u in units), "pow_max": max(u["area"] for u in units),
            "cena_min": round(min(tot)), "cena_max": round(max(tot)),
            "m2_min": round(min(m2)), "m2_max": round(max(m2)), "m2_med": round(st.median(m2)),
            "m2_sr": round(sum(m2) / len(m2)), "data": max(u["data"] for u in units)}


def ukey(u):
    # numer lokalu bez doklejonego UUID (od 11.11.2026 część deweloperów dopisuje "_<uuid>"),
    # ulica sprowadzona do rdzenia - inaczej porównanie z plikiem sprzed zmiany struktury się rozjeżdża
    return (u["ds"], W.norm(u["miejsc"]), W.street_core(u["ulica"]), W.norm(W.short_unit(u["unit"])))


def pair(now, old):
    """Paruje lokale z obecnego pliku z lokalami ze starszego pliku tego samego zbioru.
    1) ten sam numer lokalu (bez UUID),
    2) numer będący końcówką drugiego (np. 'B2.C.1.1' -> 'NF_SV-B2.C.1.1'),
    3) ten sam typ i metraż w zbiorze, gdy deweloper zmienił numerację (np. przy nowej strukturze plików od 11.11.2026).
    Zwraca {id(lokal_teraz): lokal_stary}."""
    out, used = {}, set()
    by_key = {}
    for u in old:
        by_key.setdefault(ukey(u), u)
    for u in now:
        o = by_key.get(ukey(u))
        if o is not None and id(o) not in used:
            out[id(u)] = o
            used.add(id(o))
    ds_now, ds_old = {}, {}
    for u in now:
        if id(u) not in out:
            ds_now.setdefault(u["ds"], []).append(u)
    for u in old:
        if id(u) not in used:
            ds_old.setdefault(u["ds"], []).append(u)
    for ds, rest in ds_now.items():
        cand = ds_old.get(ds, [])
        if not cand:
            continue
        raw = lambda x: str(W.short_unit(x["unit"])).strip().lower()

        def suffix(a, b):
            """b jest końcówką a, odciętą separatorem: 'nf_sv-b2.c.1.1' / 'b2.c.1.1'"""
            return (len(a) > len(b) and len(W.alnum(b)) >= 3 and a.endswith(b)
                    and not a[-len(b) - 1].isalnum())
        for u in rest:
            a = raw(u)
            hits = [o for o in cand if id(o) not in used and (suffix(a, raw(o)) or suffix(raw(o), a))]
            if len(hits) == 1:
                out[id(u)] = hits[0]
                used.add(id(hits[0]))
        sig = lambda x: (x["typ"], round(x["area"], 2))
        rest = [u for u in rest if id(u) not in out]
        cand = [o for o in cand if id(o) not in used]
        cn, co = {}, {}
        for u in rest:
            cn.setdefault(sig(u), []).append(u)
        for o in cand:
            co.setdefault(sig(o), []).append(o)
        for k, us in cn.items():
            os_ = co.get(k, [])
            # 3) ten sam typ i metraż; przy kilku identycznych lokalach i tej samej ich liczbie
            #    paruj po kolejności ceny (deweloper zmienił numerację, a układy są te same)
            if us and len(us) == len(os_):
                for a, b in zip(sorted(us, key=lambda x: x["ppm2"]), sorted(os_, key=lambda x: x["ppm2"])):
                    out[id(a)] = b
                    used.add(id(b))
    return out


def main():
    cfg = W.config()
    today = dt.date.today()
    t0 = time.time()
    if need_discovery(cfg):
        log("Lista zbiorów nieaktualna – uruchamiam wyszukiwanie...")
        import wyszukaj_zbiory
        wyszukaj_zbiory.main()
    zb = json.loads((W.DATA / "zbiory.json").read_text(encoding="utf-8"))
    log(f"Zbiorów do pobrania: {len(zb['zbiory'])} (lista z {zb['zaktualizowano']})")

    per = {"teraz": [], "tydzien": [], "miesiac": []}
    sources = []
    with ThreadPoolExecutor(6) as ex:
        futs = [ex.submit(load_dataset, ds, cfg["obszary"], today) for ds in zb["zbiory"]]
        for f in as_completed(futs):
            try:
                ds, out, status = f.result()
            except Exception as e:  # noqa: BLE001
                log(f"! błąd zbioru: {str(e)[:200]}")
                continue
            src = {"id": ds["id"], "tytul": ds["tytul"], "wystawca": ds["wystawca"], "status": status}
            if out:
                for k in per:
                    per[k] += out[k] or []
                src.update({k: (out[k][0]["data"] if out[k] else None) for k in per})
                src["lokali"] = len(out["teraz"] or [])
            sources.append(src)
    log(f"Lokali teraz: {len(per['teraz'])}, tydzień temu: {len(per['tydzien'])}, miesiąc temu: {len(per['miesiac'])}")
    if not per["teraz"]:
        log("Brak lokali – przerywam bez zapisu.")
        (W.DATA / "raport.txt").write_text("\n".join(LOG), encoding="utf-8")
        return 1

    # jeden lokal może być w dwóch zbiorach (np. zbiór 2025 i 2026) – zostaw nowszy
    def dedupe(rows):
        best = {}
        for u in rows:
            k = (W.norm(u["firma"]), W.norm(u["miejsc"]), W.norm(u["ulica"]), W.norm(u["unit"]), round(u["area"]))
            if k not in best or (u["data"], u["ds"]) > (best[k]["data"], best[k]["ds"]):
                best[k] = u
        return list(best.values())

    for k in per:
        per[k] = dedupe(per[k])
    pary = {k: pair(per["teraz"], per[k]) for k in ("tydzien", "miesiac")}
    sparowane = {k: {id(o) for o in pary[k].values()} for k in pary}

    manual = raport_xlsx.read_manual(W.ROOT / "dane_reczne" / "standard.xlsx")
    marki = cfg.get("marki", {})
    obszary_out = []
    trend_now = {}
    for o in cfg["obszary"]:
        inv = {}
        for u in (u for u in per["teraz"] if u["obszar"] == o["id"]):
            firma = u["firma"] or "?"
            key = W.inv_key(firma, u["miejsc"], u["ulica"], marki)
            it = inv.setdefault(key, {"klucz": key, "spolki": set(), "deweloper": W.brand(firma, marki),
                                      "miejscowosc": u["miejsc"], "ulice": {}, "nazwa_z_danych": u["inw"],
                                      "prospekt": u["prospekt"], "lokale": []})
            it["lokale"].append(u)
            it["spolki"].add(firma)
            it["ulice"][u["ulica"]] = it["ulice"].get(u["ulica"], 0) + 1
            it["prospekt"] = it["prospekt"] or u["prospekt"]
        for it in inv.values():
            it["ulica"] = max(it["ulice"], key=it["ulice"].get)
            it["spolka"] = ", ".join(sorted(it["spolki"]))
        # stare lokale (tydzień/miesiąc) przypisz do inwestycji po tym samym kluczu
        old = {"tydzien": {}, "miesiac": {}}
        for p in old:
            for u in (u for u in per[p] if u["obszar"] == o["id"]):
                old[p].setdefault(W.inv_key(u["firma"] or "?", u["miejsc"], u["ulica"], marki), []).append(u)

        items = []
        for key, it in inv.items():
            lok = []
            for u in sorted(it["lokale"], key=lambda x: (x["typ"], x["area"], x["unit"])):
                w, m = pary["tydzien"].get(id(u)), pary["miesiac"].get(id(u))
                lok.append({"nr": W.short_unit(u["unit"]), "typ": u["typ"], "pow": u["area"], "m2": u["ppm2"],
                            "pokoje": u.get("pokoje") or None,
                            "cena": round(u["total"] or u["ppm2"] * u["area"]),
                            "m2_tydz": w["ppm2"] if w else None, "m2_mies": m["ppm2"] if m else None,
                            "zm_tydz": round(u["ppm2"] / w["ppm2"] - 1, 4) if w else None,
                            "zm_mies": round(u["ppm2"] / m["ppm2"] - 1, 4) if m else None,
                            "nowy_tydz": (not w) and bool(old["tydzien"]), "nowy_mies": (not m) and bool(old["miesiac"])})
            zt = [x["zm_tydz"] for x in lok if x["zm_tydz"] is not None]
            zm = [x["zm_mies"] for x in lok if x["zm_mies"] is not None]
            sprzed_t = [u for u in old["tydzien"].get(key, []) if id(u) not in sparowane["tydzien"]]
            sprzed_m = [u for u in old["miesiac"].get(key, []) if id(u) not in sparowane["miesiac"]]
            r = manual.get(key, {})
            rec = {
                "klucz": key, "deweloper": r.get("Deweloper") or it["deweloper"], "spolka": it["spolka"],
                "inwestycja": r.get("Inwestycja") or it["nazwa_z_danych"] or f"{it['miejscowosc']} {it['ulica']}".strip(),
                "miejscowosc": it["miejscowosc"], "ulica": it["ulica"],
                "url": r.get("Strona www") or it["prospekt"],
                "typy": sorted({x["typ"] for x in lok}),
                "teraz": stats(it["lokale"]), "tydzien": stats(old["tydzien"].get(key)),
                "miesiac": stats(old["miesiac"].get(key)),
                "zmiana_tydz": round(sum(zt) / len(zt), 4) if zt else None, "n_por_tydz": len(zt),
                "zmiana_mies": round(sum(zm) / len(zm), 4) if zm else None, "n_por_mies": len(zm),
                "zdjete_tydz": [{"nr": W.short_unit(u["unit"]), "pow": u["area"], "m2": u["ppm2"]} for u in sprzed_t],
                "zdjete_mies": len(sprzed_m),
                "reczne": {k: v for k, v in r.items() if k not in ("Klucz", "Obszar") and k not in raport_xlsx.PRIVATE and v},
                "lokale": lok,
            }
            items.append(rec)
            trend_now[key] = {"m2_med": rec["teraz"]["m2_med"], "n": rec["teraz"]["n"]}
        # inwestycje tylko z danymi ręcznymi (brak w dane.gov.pl)
        for key, r in manual.items():
            if r.get("Obszar", "").strip().lower() in (o["id"], W.norm(o["nazwa"])) and key not in inv:
                items.append({"klucz": key, "deweloper": r.get("Deweloper", ""), "inwestycja": r.get("Inwestycja", ""),
                              "url": r.get("Strona www", ""), "typy": [], "teraz": None, "tydzien": None,
                              "miesiac": None, "zmiana_tydz": None, "zmiana_mies": None, "n_por_tydz": 0,
                              "n_por_mies": 0, "zdjete_tydz": [], "zdjete_mies": 0, "tylko_reczne": True,
                              "reczne": {k: v for k, v in r.items() if k not in ("Klucz", "Obszar") and k not in raport_xlsx.PRIVATE and v},
                              "lokale": []})
        items.sort(key=lambda x: (x["teraz"] is None, W.norm(x["deweloper"]), W.norm(x["inwestycja"])))
        obszary_out.append({"id": o["id"], "nazwa": o["nazwa"], "inwestycje": items})
        log(f"{o['nazwa']}: {sum(1 for i in items if i['teraz'])} inwestycji z danymi, "
            f"{sum(len(i['lokale']) for i in items)} lokali")

    daty = {"teraz": today.isoformat(), "tydzien": (today - dt.timedelta(days=7)).isoformat(),
            "miesiac": (today - dt.timedelta(days=28)).isoformat()}
    latest = {"wygenerowano": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "daty": daty,
              "przedzialy": cfg.get("przedzialy", {}), "obszary": obszary_out,
              "zrodla": sorted(sources, key=lambda s: (s["status"] != "ok", W.norm(s["wystawca"])))}
    (W.DATA / "latest.json").write_text(json.dumps(latest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    tp = W.DATA / "trend.json"
    trend = json.loads(tp.read_text(encoding="utf-8")) if tp.exists() else {}
    trend[today.isoformat()] = trend_now
    tp.write_text(json.dumps(dict(sorted(trend.items())), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    rd = W.DATA / "raporty"
    rd.mkdir(parents=True, exist_ok=True)
    for o in obszary_out:
        raport_xlsx.write_report(rd / f"{o['id']}.xlsx", o, daty)
        rows = [{"Deweloper": i["deweloper"], "Inwestycja": i["inwestycja"], "Nr lokalu": l["nr"], "Typ": l["typ"],
                 "Powierzchnia m2": l["pow"], "Pokoje": l.get("pokoje"), "Cena za m2": l["m2"], "Cena": l["cena"],
                 "Cena za m2 tydzień temu": l["m2_tydz"], "Zmiana tydzień": l["zm_tydz"],
                 "Cena za m2 miesiąc temu": l["m2_mies"], "Zmiana miesiąc": l["zm_mies"]}
                for i in o["inwestycje"] for l in i["lokale"]]
        pd.DataFrame(rows).to_csv(rd / f"{o['id']}_lokale.csv", index=False, encoding="utf-8-sig")
    log(f"Gotowe w {time.time() - t0:.0f} s")
    (W.DATA / "raport.txt").write_text("\n".join(LOG), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
