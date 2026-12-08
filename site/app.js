"use strict";
// Strona czyta data/latest.json i data/trend.json (aktualizowane co tydzień przez GitHub Actions).

const nf0 = new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 0 });
const nf2 = new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 2 });
const STANDARD = ["Gabinet (usytuowanie)", "Droga wewnętrzna", "Kanalizacja wód deszczowych", "Drzwi wejściowe",
  "Okna", "Rolety", "Parapety", "Elewacja (materiał i grubość ocieplenia, współczynniki)", "Ogrzewanie",
  "Woda ogrodowa", "Kanalizacja", "Garaż", "Taras", "Ogrodzenie", "Miejsca parkingowe",
  "Instalacja światłowodowa", "Inne", "Opcje dodatkowe"];

const S = { data: null, trend: {}, area: null, sort: { k: "deweloper", dir: 1 }, open: new Set(), okres: "tydz" };
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const dpl = (iso) => iso ? iso.split("-").reverse().join(".") : "–";
const pct = (x) => {
  if (x == null) return "–";
  const r = Math.round(x * 1000) / 10;            // zaokrąglenie do 0,1 p.p.
  if (r === 0) return `<span>0,0%</span>`;        // bez "-0,0%" i bez koloru
  return `<span class="${r > 0 ? "up" : "down"}">${r > 0 ? "+" : ""}${r.toFixed(1).replace(".", ",")}%</span>`;
};
const rng = (a, b, f = nf0) => a == null ? "–" : (Math.round(a) === Math.round(b) ? f.format(a) : `${f.format(a)} – ${f.format(b)}`);
const median = (a) => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
const mean = (a) => a.length ? a.reduce((x, y) => x + y, 0) / a.length : null;

async function init() {
  try {
    const [d, t] = await Promise.all([
      fetch("data/latest.json", { cache: "no-cache" }).then((r) => r.json()),
      fetch("data/trend.json", { cache: "no-cache" }).then((r) => r.ok ? r.json() : {}).catch(() => ({})),
    ]);
    S.data = d; S.trend = t;
  } catch (e) {
    $("#meta").textContent = "Nie udało się wczytać danych (data/latest.json). Uruchom workflow na GitHubie.";
    return;
  }
  const d = S.data;
  $("#meta").innerHTML = `Stan na <b>${dpl(d.daty.teraz)}</b> · porównanie z ${dpl(d.daty.tydzien)} (tydzień) i ${dpl(d.daty.miesiac)} (miesiąc) · źródło: dane.gov.pl, ceny ofertowe`;
  $("#foot").textContent = `Wygenerowano: ${d.wygenerowano}. Aktualizacja automatyczna w każdy poniedziałek.`;
  const hash = location.hash.slice(1);
  S.area = d.obszary.find((o) => o.id === hash) ? hash : d.obszary[0].id;
  $("#tabs").innerHTML = d.obszary.map((o) => `<button data-id="${o.id}" role="tab">${esc(o.nazwa)}</button>`).join("");
  $("#tabs").onclick = (e) => { const b = e.target.closest("button"); if (b) { S.area = b.dataset.id; S.open.clear(); location.hash = S.area; render(); } };
  window.addEventListener("hashchange", () => {
    const h = location.hash.slice(1);
    if (h !== S.area && S.data.obszary.some((o) => o.id === h)) { S.area = h; S.open.clear(); render(); }
  });
  ["#f-typ", "#f-od", "#f-do", "#f-q", "#f-reczne"].forEach((id) => $(id).addEventListener("input", render));
  $("#t-inw thead").onclick = (e) => {
    const th = e.target.closest("th[data-s]"); if (!th) return;
    S.sort = { k: th.dataset.s, dir: S.sort.k === th.dataset.s ? -S.sort.dir : 1 }; render();
  };
  $("#t-inw tbody").onclick = (e) => {
    if (e.target.closest("a")) return;
    const tr = e.target.closest("tr.row"); if (!tr) return;
    const k = tr.dataset.k; S.open.has(k) ? S.open.delete(k) : S.open.add(k); render();
  };
  $("#zm-okres").onclick = (e) => { const b = e.target.closest("button"); if (b) { S.okres = b.dataset.v; render(); } };
  render();
}

function filters() {
  return { typ: $("#f-typ").value, od: parseFloat($("#f-od").value), do: parseFloat($("#f-do").value),
    q: $("#f-q").value.trim().toLowerCase(), reczne: $("#f-reczne").checked };
}
function unitOk(l, f) {
  return (!f.typ || l.typ === f.typ) && (isNaN(f.od) || l.pow >= f.od) && (isNaN(f.do) || l.pow <= f.do);
}

// statystyki inwestycji liczone z lokali po filtrach
function view(inv, f) {
  const lok = inv.lokale.filter((l) => unitOk(l, f));
  const filtered = lok.length !== inv.lokale.length;
  if (!lok.length) return { inv, lok, empty: true };
  const m2 = lok.map((l) => l.m2), zt = lok.map((l) => l.zm_tydz).filter((x) => x != null), zm = lok.map((l) => l.zm_mies).filter((x) => x != null);
  return {
    inv, lok, filtered,
    pow: [Math.min(...lok.map((l) => l.pow)), Math.max(...lok.map((l) => l.pow))],
    cena: [Math.min(...lok.map((l) => l.cena)), Math.max(...lok.map((l) => l.cena))],
    m2: [Math.min(...m2), Math.max(...m2)], med: median(m2),
    zt: mean(zt), nzt: zt.length, zm: mean(zm), nzm: zm.length, n: lok.length,
  };
}

function render() {
  const d = S.data, area = d.obszary.find((o) => o.id === S.area), f = filters();
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.id === S.area));
  document.querySelectorAll("#zm-okres button").forEach((b) => b.classList.toggle("on", b.dataset.v === S.okres));
  let rows = area.inwestycje.map((i) => view(i, f)).filter((v) => {
    if (v.inv.tylko_reczne) return f.reczne && !f.typ && isNaN(f.od) && isNaN(f.do);
    return !v.empty;
  });
  if (f.q) rows = rows.filter((v) => `${v.inv.deweloper} ${v.inv.inwestycja} ${v.inv.miejscowosc || ""} ${v.inv.ulica || ""} ${v.inv.spolka || ""}`.toLowerCase().includes(f.q));
  const key = { deweloper: (v) => v.inv.deweloper.toLowerCase(), inwestycja: (v) => v.inv.inwestycja.toLowerCase(), pow: (v) => v.pow?.[0], cena: (v) => v.cena?.[0], m2: (v) => v.m2?.[0], med: (v) => v.med, zt: (v) => v.zt, zm: (v) => v.zm, n: (v) => v.n }[S.sort.k];
  rows.sort((a, b) => {
    const ra = !!a.inv.tylko_reczne, rb = !!b.inv.tylko_reczne;
    if (ra !== rb) return ra ? 1 : -1;            // inwestycje bez cennika zawsze na końcu
    const x = key(a), y = key(b); if (x == null) return 1; if (y == null) return -1; return (x > y ? 1 : x < y ? -1 : 0) * S.sort.dir; });
  renderKpi(rows); renderTable(rows); renderZmiany(rows); renderPrzedzialy(rows); renderPobierz(area); renderZrodla();
}

function renderKpi(rows) {
  const lok = rows.flatMap((v) => v.lok || []);
  const m = lok.filter((l) => l.typ === "Mieszkanie").map((l) => l.m2), h = lok.filter((l) => l.typ === "Dom").map((l) => l.m2);
  const zt = lok.map((l) => l.zm_tydz).filter((x) => x != null), zm = lok.map((l) => l.zm_mies).filter((x) => x != null);
  const k = [
    ["Inwestycje z cennikiem", rows.filter((v) => !v.inv.tylko_reczne).length],
    ["Lokale w ofercie", nf0.format(lok.length)],
    ["Mediana zł/m² – mieszkania", m.length ? nf0.format(median(m)) : "–"],
    ["Mediana zł/m² – domy", h.length ? nf0.format(median(h)) : "–"],
    ["Zmiana cen – tydzień", pct(mean(zt))],
    ["Zmiana cen – miesiąc", pct(mean(zm))],
  ];
  $("#kpi").innerHTML = k.map(([l, v]) => `<div class="kpi"><div class="l">${l}</div><div class="v">${v}</div></div>`).join("");
}

function renderTable(rows) {
  const html = rows.map((v) => {
    const i = v.inv, k = esc(i.klucz), open = S.open.has(i.klucz);
    const name = i.url ? `<a href="${esc(i.url)}" target="_blank" rel="noopener">${esc(i.inwestycja)}</a>` : esc(i.inwestycja);
    const st = i.reczne?.Status ? `<br><span class="tag warn">${esc(i.reczne.Status)}</span>` : "";
    if (i.tylko_reczne) {
      return `<tr class="row${open ? " open" : ""}" data-k="${k}"><td>${esc(i.deweloper)}</td><td>${name}${st}<br><span class="tag">brak cennika w dane.gov.pl</span></td><td colspan="8" class="muted">—</td></tr>` + (open ? detail(v) : "");
    }
    const n = [i.teraz?.n, i.tydzien?.n, i.miesiac?.n].map((x) => x ?? "–").join(" / ");
    return `<tr class="row${open ? " open" : ""}" data-k="${k}">
      <td>${esc(i.deweloper)}</td>
      <td>${name}<br><span class="muted small">${esc([i.miejscowosc, i.ulica].filter(Boolean).join(", "))}</span>${st}${v.filtered ? ' <span class="tag">filtr</span>' : ""}</td>
      <td>${i.typy.map((t) => `<span class="tag">${t === "Dom" ? "dom" : "mieszk."}</span>`).join("")}</td>
      <td class="num">${rng(v.pow[0], v.pow[1], nf2)}</td>
      <td class="num">${rng(v.cena[0], v.cena[1])} zł</td>
      <td class="num">${rng(v.m2[0], v.m2[1])}</td>
      <td class="num"><b>${nf0.format(v.med)}</b></td>
      <td class="num">${pct(v.zt)}<br><span class="muted small">${v.nzt ? v.nzt + " lok." : ""}</span></td>
      <td class="num">${pct(v.zm)}<br><span class="muted small">${v.nzm ? v.nzm + " lok." : ""}</span></td>
      <td class="num">${v.filtered ? v.n + " <span class='muted small'>(filtr)</span>" : n}</td>
    </tr>` + (open ? detail(v) : "");
  }).join("");
  $("#t-inw tbody").innerHTML = html || `<tr><td colspan="10" class="muted">Brak inwestycji dla wybranych filtrów.</td></tr>`;
  rows.filter((v) => S.open.has(v.inv.klucz)).forEach(drawTrend);
}

function detail(v) {
  const i = v.inv, r = i.reczne || {};
  const facts = [["Spółka", i.spolka], ["Działka", r["Działka"]], ["Ilość lokali w etapie", r["Ilość lokali w etapie"]],
    ["Liczba pokoi", r["Liczba pokoi"]], ...STANDARD.map((s) => [s.replace(" (materiał i grubość ocieplenia, współczynniki)", ""), r[s]])]
    .filter(([, x]) => x);
  const std = facts.length ? `<dl>${facts.map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join("")}</dl>`
    : `<p class="muted small">Brak danych o standardzie. Uzupełnij wiersz w <code>dane_reczne/standard.xlsx</code> z kluczem:<br><code>${esc(i.klucz)}</code></p>`;
  const lok = (v.lok || []).map((l) => `<tr><td>${esc(l.nr)}</td><td>${l.typ === "Dom" ? "dom" : "mieszk."}</td><td class="num">${nf2.format(l.pow)}</td><td class="num">${l.pokoje ?? ""}</td>
    <td class="num">${nf0.format(l.cena)}</td><td class="num">${nf0.format(l.m2)}</td>
    <td class="num">${l.m2_tydz ? nf0.format(l.m2_tydz) : "–"}</td><td class="num">${pct(l.zm_tydz)}</td>
    <td class="num">${l.m2_mies ? nf0.format(l.m2_mies) : "–"}</td><td class="num">${pct(l.zm_mies)}</td></tr>`).join("");
  const gone = (i.zdjete_tydz || []).length ? `<p class="small muted">Zdjęte z oferty w ostatnim tygodniu: ${i.zdjete_tydz.map((z) => `${esc(z.nr)} (${nf2.format(z.pow)} m²)`).join(", ")}</p>` : "";
  return `<tr class="detail"><td colspan="10"><div class="det">
    <div><h3>Standard i informacje</h3>${std}</div>
    <div>${i.tylko_reczne ? "" : `<h3>Trend mediany ceny za m²</h3><div class="chart"><canvas id="ch-${cssId(i.klucz)}"></canvas></div>`}
      ${lok ? `<h3>Lokale w ofercie (${v.lok.length})</h3><div class="scroll"><table class="grid compact"><thead><tr><th>Nr</th><th>Typ</th><th class="num">m²</th><th class="num">pok.</th><th class="num">Cena</th><th class="num">zł/m²</th><th class="num">tydz. temu</th><th class="num">zm.</th><th class="num">mies. temu</th><th class="num">zm.</th></tr></thead><tbody>${lok}</tbody></table></div>` : ""}
      ${gone}</div></div></td></tr>`;
}

const cssId = (k) => "x" + Array.from(k).reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7).toString(36);
const charts = {};
function drawTrend(v) {
  if (!window.Chart || v.inv.tylko_reczne) return;
  const id = "ch-" + cssId(v.inv.klucz), el = document.getElementById(id); if (!el) return;
  const dates = Object.keys(S.trend).sort();
  const pts = dates.map((d) => S.trend[d][v.inv.klucz]?.m2_med ?? null);
  // dołóż punkty z cenników sprzed tygodnia/miesiąca, jeśli historia jest jeszcze krótka
  const extra = [["miesiac", S.data.daty.miesiac], ["tydzien", S.data.daty.tydzien]].filter(([k, d]) => v.inv[k] && !dates.includes(d) && d < (dates[0] || "9"));
  const labels = [...extra.map(([, d]) => d), ...dates], data = [...extra.map(([k]) => v.inv[k].m2_med), ...pts];
  if (charts[id]) charts[id].destroy();
  charts[id] = new Chart(el, { type: "line", data: { labels: labels.map(dpl), datasets: [{ data, borderColor: "#2456c9", backgroundColor: "#2456c9", tension: 0, spanGaps: true }] },
    options: { maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { ticks: { callback: (x) => nf0.format(x) } } } } });
}

function renderZmiany(rows) {
  const t = S.okres === "tydz";
  const ch = rows.flatMap((v) => (v.lok || []).filter((l) => (t ? l.zm_tydz : l.zm_mies) != null && Math.abs(t ? l.zm_tydz : l.zm_mies) >= 0.001)
    .map((l) => ({ v, l, z: t ? l.zm_tydz : l.zm_mies, p: t ? l.m2_tydz : l.m2_mies })));
  ch.sort((a, b) => a.z - b.z);
  const nowe = rows.flatMap((v) => (v.lok || []).filter((l) => t ? l.nowy_tydz : l.nowy_mies));
  const zdj = rows.reduce((s, v) => s + (t ? (v.inv.zdjete_tydz || []).length : (v.inv.zdjete_mies || 0)), 0);
  const down = ch.filter((x) => x.z < 0).length, up = ch.filter((x) => x.z > 0).length;
  const head = `<p>Obniżki: <b class="down">${down}</b> · podwyżki: <b class="up">${up}</b> · nowe lokale w ofercie: <b>${nowe.length}</b> · zdjęte z oferty: <b>${zdj}</b></p>`;
  const tbl = ch.length ? `<div class="scroll"><table class="grid compact"><thead><tr><th>Deweloper</th><th>Inwestycja</th><th>Lokal</th><th class="num">m²</th><th class="num">było zł/m²</th><th class="num">jest zł/m²</th><th class="num">zmiana</th></tr></thead><tbody>${
    ch.slice(0, 200).map(({ v, l, z, p }) => `<tr><td>${esc(v.inv.deweloper)}</td><td>${esc(v.inv.inwestycja)}</td><td>${esc(l.nr)}</td><td class="num">${nf2.format(l.pow)}</td><td class="num">${nf0.format(p)}</td><td class="num">${nf0.format(l.m2)}</td><td class="num">${pct(z)}</td></tr>`).join("")
  }</tbody></table></div>` : `<p class="muted">Brak zmian cen w tym okresie.</p>`;
  $("#zmiany").innerHTML = head + tbl;
}

function renderPrzedzialy(rows) {
  const p = S.data.przedzialy || { od: 30, do: 200, krok: 10 };
  const devs = [...new Set(rows.filter((v) => v.lok?.length).map((v) => v.inv.deweloper))].sort((a, b) => a.localeCompare(b, "pl"));
  const bucket = (a) => a < p.od ? `< ${p.od}` : a >= p.do ? `${p.do}+` : `${Math.floor((a - p.od) / p.krok) * p.krok + p.od}–${Math.floor((a - p.od) / p.krok) * p.krok + p.od + p.krok}`;
  const order = [`< ${p.od}`]; for (let x = p.od; x < p.do; x += p.krok) order.push(`${x}–${x + p.krok}`); order.push(`${p.do}+`);
  const cells = {};
  rows.forEach((v) => (v.lok || []).forEach((l) => { const k = bucket(l.pow) + "|" + v.inv.deweloper; (cells[k] ||= []).push(l); }));
  const used = order.filter((b) => devs.some((d) => cells[b + "|" + d]));
  if (!used.length) { $("#t-przedzialy").innerHTML = `<tr><td class="muted">Brak lokali.</td></tr>`; return; }
  const cell = (ls) => { if (!ls) return "<td></td>"; const zt = mean(ls.map((l) => l.zm_tydz).filter((x) => x != null));
    return `<td class="num"><b>${nf0.format(median(ls.map((l) => l.m2)))}</b><br><span class="muted small">${ls.length} lok. · ${zt == null ? "" : pct(zt)}</span></td>`; };
  $("#t-przedzialy").innerHTML = `<thead><tr><th>m²</th>${devs.map((d) => `<th class="num">${esc(d)}</th>`).join("")}<th class="num">Wszyscy</th></tr></thead><tbody>${
    used.map((b) => `<tr><td><b>${b}</b></td>${devs.map((d) => cell(cells[b + "|" + d])).join("")}${cell(devs.flatMap((d) => cells[b + "|" + d] || []))}</tr>`).join("")}</tbody>`;
}

function renderPobierz(area) {
  $("#pobierz").innerHTML = `<span class="dl"><a href="data/raporty/${area.id}.xlsx" download>Raport XLSX – ${esc(area.nazwa)} (układ jak arkusz analizy konkurencji)</a><a href="data/raporty/${area.id}_lokale.csv" download>Wszystkie lokale – CSV</a></span>`;
}

function renderZrodla() {
  const z = S.data.zrodla || [];
  $("#t-zrodla").innerHTML = `<thead><tr><th>Wystawca</th><th>Zbiór</th><th>Status</th><th>Cennik</th><th>Tydzień</th><th>Miesiąc</th></tr></thead><tbody>${
    z.map((s) => `<tr><td>${esc(s.wystawca)}</td><td><a href="https://dane.gov.pl/pl/dataset/${s.id}" target="_blank" rel="noopener">${esc(s.tytul)}</a></td><td>${esc(s.status)}</td><td>${dpl(s.teraz)}</td><td>${dpl(s.tydzien)}</td><td>${dpl(s.miesiac)}</td></tr>`).join("")}</tbody>`;
}

init();
