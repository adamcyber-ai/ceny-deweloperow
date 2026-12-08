"""Szuka na dane.gov.pl zbiorów cenowych deweloperów, które mają lokale w obszarach z config.yaml.
Wynik: data/zbiory.json (lista zbiorów do cotygodniowego pobierania).

Uruchamiane automatycznie raz na ~4 tygodnie (albo ręcznie: python scraper/wyszukaj_zbiory.py).
"""
import datetime as dt
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import wspolne as W


def institutions():
    out, page, seen = [], 1, set()
    while True:
        js = W.fetch(f"{W.API}/institutions?per_page=100&page={page}&sort=-id")
        items = js.get("data", [])
        out += [it for it in items if it["id"] not in seen]
        seen.update(it["id"] for it in items)
        if not items or not js.get("links", {}).get("next"):
            return out
        page += 1


def candidate_institutions(cfg):
    ws = cfg["wyszukiwanie"]
    res = []
    for it in institutions():
        a = it.get("attributes", {})
        if a.get("institution_type") != "developer":
            continue
        title = W.norm(__import__("re").sub(r"<[^>]+>", "", a.get("title", "")))
        pc = (a.get("postal_code") or "").strip()
        if pc.startswith(tuple(ws["kody_pocztowe"])) or any(W.word_in(n, title) for n in ws["nazwy"]):
            res.append((str(it["id"]), title))
    return res


def datasets_of(inst_id):
    js = W.fetch(f"{W.API}/institutions/{inst_id}/datasets?per_page=100")
    return [(str(d["id"]), d.get("attributes", {}).get("title", "")) for d in js.get("data", [])]


def check_dataset(ds_id, title, inst_title, obszary, today):
    files = W.list_files(ds_id, n=5)
    if not files or (today - files[0][0]).days > 30:
        return None
    rows, _ = W.units(W.to_frame(W.download(files[0][1], files[0][2])), title)
    hits = {}
    for u in rows:
        a = W.area_of(u, obszary)
        if a:
            hits[a] = hits.get(a, 0) + 1
    if not hits:
        return None
    return {"id": ds_id, "tytul": title, "wystawca": inst_title, "obszary": hits,
            "ostatni_plik": files[0][0].isoformat()}


def main():
    cfg = W.config()
    today = dt.date.today()
    t0 = time.time()
    insts = candidate_institutions(cfg)
    print(f"Deweloperzy do sprawdzenia: {len(insts)}", flush=True)
    ds = []
    insts = list(dict(insts).items())
    with ThreadPoolExecutor(6) as ex:
        futs = {ex.submit(datasets_of, i): (i, t) for i, t in insts}
        for f in as_completed(futs):
            i, t = futs[f]
            try:
                ds += [(d, dt_, t) for d, dt_ in f.result() if "cen" in W.norm(dt_)]
            except Exception as e:  # noqa: BLE001
                print(f"! instytucja {i}: {e}", flush=True)
    ds = list({d[0]: d for d in ds}.values())
    print(f"Zbiory cenowe: {len(ds)}", flush=True)
    found, errors = [], 0
    with ThreadPoolExecutor(6) as ex:
        futs = {ex.submit(check_dataset, d, t, it, cfg["obszary"], today): d for d, t, it in ds}
        for n, f in enumerate(as_completed(futs), 1):
            try:
                r = f.result()
                if r:
                    found.append(r)
            except Exception as e:  # noqa: BLE001
                errors += 1
                print(f"! zbiór {futs[f]}: {str(e)[:200]}", flush=True)
            if n % 100 == 0:
                print(f"  sprawdzono {n}/{len(ds)}, trafień {len(found)}", flush=True)
    found = list({r["id"]: r for r in found}.values())
    found.sort(key=lambda r: (W.norm(r["wystawca"]), int(r["id"])))
    out = {"zaktualizowano": today.isoformat(), "sprawdzone_zbiory": len(ds), "bledy": errors, "zbiory": found}
    W.DATA.mkdir(exist_ok=True)
    (W.DATA / "zbiory.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Gotowe w {time.time() - t0:.0f} s: {len(found)} zbiorów w obszarach, błędów {errors}")
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main())
