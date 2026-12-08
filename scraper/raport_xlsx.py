"""Dane ręczne (standard inwestycji) i raport XLSX w układzie arkusza "analiza konkurencji"."""
import datetime as dt
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import wspolne as W

# kolumny pliku dane_reczne/standard.xlsx (arkusz "Inwestycje")
MANUAL_COLS = ["Obszar", "Klucz", "Deweloper", "Inwestycja", "Strona www", "Status", "Działka",
               "Ilość lokali w etapie", "Liczba pokoi", "Gabinet (usytuowanie)", "Droga wewnętrzna",
               "Kanalizacja wód deszczowych", "Drzwi wejściowe", "Okna", "Rolety", "Parapety",
               "Elewacja (materiał i grubość ocieplenia, współczynniki)", "Ogrzewanie", "Woda ogrodowa",
               "Kanalizacja", "Garaż", "Taras", "Ogrodzenie", "Miejsca parkingowe", "Instalacja światłowodowa",
               "Inne", "Opcje dodatkowe", "Notatka (niewidoczna na stronie)"]
STANDARD = MANUAL_COLS[9:-1]
PRIVATE = {"Notatka (niewidoczna na stronie)"}


def read_manual(path: Path):
    """{klucz: {kolumna: tekst}}; wiersze bez klucza dostają klucz 'reczne|deweloper|inwestycja'."""
    if not path.exists():
        return {}
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb["Inwestycje"] if "Inwestycje" in wb.sheetnames else wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return {}
    head = [str(h or "").strip() for h in rows[0]]
    out = {}
    for r in rows[1:]:
        d = {h: ("" if v is None else str(v).strip()) for h, v in zip(head, r) if h}
        if not any(d.values()):
            continue
        key = d.get("Klucz") or f"reczne|{W.norm(d.get('Deweloper'))}|{W.norm(d.get('Inwestycja'))}"
        out[key] = d
    return out


def pl(x, dec=0):
    """1234567.5 -> '1.234.568' (jak we wzorze)"""
    if x is None:
        return "-"
    s = f"{x:,.{dec}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return s


def rng(a, b, unit, dec=0):
    if a is None:
        return "-"
    return f"{pl(a, dec)} {unit}" if round(a, dec) == round(b, dec) else f"{pl(a, dec)} - {pl(b, dec)} {unit}"


def pct(x):
    if x is None:
        return "-"
    r = round(x * 100, 1)
    return "0,0%" if r == 0 else f"{r:+.1f}%".replace(".", ",")


def d_pl(iso):
    return dt.date.fromisoformat(iso).strftime("%d.%m.%Y")


def write_report(path: Path, area: dict, daty: dict):
    inv = area["inwestycje"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Analiza konkurencji"
    t, w, m = (d_pl(daty[k]) for k in ("teraz", "tydzien", "miesiac"))
    labels = [
        ("status", "Status"), ("dev", "Deweloper"), ("inw", "Inwestycja"), ("www", "Strona www"),
        ("typ", "Typ"), ("metraz", "Metraż"), ("dzialka", "Działka"),
        ("c_now", f"Cena na dzień {t}"), ("m_now", f"Cena za m2 na dzień {t}"),
        ("c_w", f"Cena na dzień {w} (tydzień temu)"), ("m_w", f"Cena za m2 na dzień {w}"),
        ("c_m", f"Cena na dzień {m} (miesiąc temu)"), ("m_m", f"Cena za m2 na dzień {m}"),
        ("zt", "Zmiana ceny za m2 – tydzień (te same lokale)"), ("zm", "Zmiana ceny za m2 – miesiąc (te same lokale)"),
        ("etap", "Ilość lokali w etapie"), ("of_now", f"Ilość lokali w ofercie na {t}"),
        ("of_w", f"Ilość lokali w ofercie na {w}"), ("of_m", f"Ilość lokali w ofercie na {m}"),
        ("pokoje", "Liczba pokoi"),
    ] + [(s, s) for s in STANDARD] + [("klucz", "Klucz (dla pliku dane_reczne/standard.xlsx)")]
    red = Font(bold=True, color="FFFF0000")
    bold = Font(bold=True)
    thin = Side(style="thin", color="FFBFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    wrap = Alignment(wrap_text=True, vertical="top")
    head_fill = PatternFill("solid", fgColor="FFF2F2F2")

    ws.cell(1, 1, "L.p").font = bold
    ws.cell(1, 2, f"Stan na {t}").font = bold
    for r, (_, lab) in enumerate(labels, start=2):
        ws.cell(r, 1, r - 1)
        c = ws.cell(r, 2, lab)
        c.font = bold
        c.alignment = wrap
        c.fill = head_fill
    for j, it in enumerate(inv, start=3):
        rq = it.get("reczne", {})
        now, wk, mo = it.get("teraz"), it.get("tydzien"), it.get("miesiac")
        val = {
            "status": rq.get("Status") or ("brak w dane.gov.pl" if it.get("tylko_reczne") else ""),
            "dev": it["deweloper"], "inw": it["inwestycja"], "www": it.get("url") or "",
            "typ": ", ".join(it.get("typy", [])),
            "metraz": rng(now["pow_min"], now["pow_max"], "m2", 2) if now else "-",
            "dzialka": rq.get("Działka", ""),
            "c_now": rng(now["cena_min"], now["cena_max"], "zł") if now else "-",
            "m_now": rng(now["m2_min"], now["m2_max"], "zł/m2") if now else "-",
            "c_w": rng(wk["cena_min"], wk["cena_max"], "zł") if wk else "-",
            "m_w": rng(wk["m2_min"], wk["m2_max"], "zł/m2") if wk else "-",
            "c_m": rng(mo["cena_min"], mo["cena_max"], "zł") if mo else "-",
            "m_m": rng(mo["m2_min"], mo["m2_max"], "zł/m2") if mo else "-",
            "zt": pct(it.get("zmiana_tydz")) + (f" ({it['n_por_tydz']} lok.)" if it.get("n_por_tydz") else ""),
            "zm": pct(it.get("zmiana_mies")) + (f" ({it['n_por_mies']} lok.)" if it.get("n_por_mies") else ""),
            "etap": rq.get("Ilość lokali w etapie", ""),
            "of_now": now["n"] if now else "-", "of_w": wk["n"] if wk else "-", "of_m": mo["n"] if mo else "-",
            "pokoje": rq.get("Liczba pokoi") or ", ".join(sorted({str(l["pokoje"]) for l in it["lokale"] if l.get("pokoje")})),
            "klucz": it["klucz"],
        }
        for s in STANDARD:
            val[s] = rq.get(s, "")
        for r, (k, _) in enumerate(labels, start=2):
            c = ws.cell(r, j, val.get(k, ""))
            c.alignment = wrap
            c.border = border
            if k in ("dev", "inw"):
                c.font = bold
            elif k in ("status", "m_now", "zt", "zm"):
                c.font = red
            elif k == "klucz":
                c.font = Font(size=8, color="FF808080")
        ws.column_dimensions[get_column_letter(j)].width = 26
    ws.column_dimensions["A"].width = 4
    ws.column_dimensions["B"].width = 30
    ws.freeze_panes = "C5"

    # drugi arkusz: wszystkie lokale
    ws2 = wb.create_sheet("Lokale")
    head = ["Deweloper", "Inwestycja", "Nr lokalu", "Typ", "Powierzchnia m2", "Cena za m2", "Cena",
            f"Cena za m2 {w}", "Zmiana tydzień", f"Cena za m2 {m}", "Zmiana miesiąc"]
    ws2.append(head)
    for c in ws2[1]:
        c.font = bold
        c.fill = head_fill
    for it in inv:
        for l in it["lokale"]:
            ws2.append([it["deweloper"], it["inwestycja"], l["nr"], l["typ"], l["pow"], l["m2"], l["cena"],
                        l["m2_tydz"], l["zm_tydz"], l["m2_mies"], l["zm_mies"]])
    for row in ws2.iter_rows(min_row=2):
        row[5].number_format = row[6].number_format = row[7].number_format = row[9].number_format = "#,##0"
        row[8].number_format = row[10].number_format = "+0.0%;-0.0%;0.0%"
    for col, wdt in zip("ABCDEFGHIJK", (22, 30, 14, 12, 14, 12, 12, 16, 13, 16, 13)):
        ws2.column_dimensions[col].width = wdt
    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = ws2.dimensions
    wb.save(path)
