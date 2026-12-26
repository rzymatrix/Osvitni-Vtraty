"use strict";
/* Дашборд «Освітні втрати». Дизайн і поведінка — з prototype-dashboard/index.html;
   усі числа рахує сервер (/api/my-report) за розкладом, який завантажив користувач. */

/* ======================= дати, формат ======================= */
const DAY0 = Date.UTC(2026, 7, 1);           // день 0; дати на сторінці — номери днів від нього
const dayIdx = iso => { const [y, m, d] = iso.split("-").map(Number); return Math.round((Date.UTC(y, m - 1, d) - DAY0) / 864e5); };
const isoOf = i => new Date(DAY0 + i * 864e5).toISOString().slice(0, 10);
const dow = i => new Date(DAY0 + i * 864e5).getUTCDay();     // 0 = неділя
const fmtDate = iso => iso.split("-").reverse().join(".");
const nf1 = new Intl.NumberFormat("uk-UA", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
const nf0 = new Intl.NumberFormat("uk-UA", { maximumFractionDigits: 0 });
const hrs = m => nf0.format(Math.round(m / 60));
const hrs1 = m => nf1.format(m / 60);
const pct = (a, b) => b ? 100 * a / b : 0;
const p1 = v => nf1.format(v);
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const escT = s => esc(esc(s));   // для data-tip: атрибут потім вставляється як HTML
const plural = (n, one, few, many) => { n = Math.abs(Math.round(n)) % 100; const d = n % 10;
  return n > 10 && n < 20 ? many : d === 1 ? one : d >= 2 && d <= 4 ? few : many; };
const dayWord = n => plural(n, "день", "дні", "днів");
const monday = d => d - (dow(d) + 6) % 7;
const $ = id => document.getElementById(id);

/* ======================= дані з сервера ======================= */
let TODAY, CLASSES = [], SUBJECTS = [];
const SUBJ_CLASSES = new Map();   // предмет -> у скількох класах він є
try { localStorage.removeItem("osvitni-my-timetable"); } catch (e) {}   // раніше розклад зберігався тут
let S = null, DEFAULTS = null;    // налаштування розрахунку і їхні типові значення
let PERIOD = null;                // { from, to }
// classIds — вибір на вкладці «Класи» (спочатку порожній);
// subjects / subjCls — вибрані предмети і класи на вкладці «Предмети» (спочатку: жодного предмета, усі класи)
let VIEW = { mode: "school", classIds: [], subjects: [], subjCls: [], showAll: { subjects: false, classes: false } };

async function api(path, options) {
  let r;
  try { r = await fetch(path, options); } catch (e) { throw new Error("Сервер не відповідає. Перевірте, чи запущено застосунок."); }
  const data = await r.json().catch(() => null);
  if (!r.ok || !data) throw new Error(data?.error?.message || "Сервер повернув помилку.");
  return data;
}
const reports = new Map();        // що вибрано -> звіт; очищується, коли змінюються налаштування
async function loadReport(url, options, key) {
  const R = await api(url, options);
  R.d0 = dayIdx(R.from); R.d1 = dayIdx(R.to);
  R.days = Object.fromEntries(Object.entries(R.days).map(([iso, x]) => [dayIdx(iso), x]));
  if (reports.size > 40) reports.clear();
  reports.set(key, R);
  return R;
}

// період аналізу пам'ятає браузер; «до сьогодні» зберігається як "today" і рухається разом із датою
const PERIOD_KEY = "osvitni-period";
function loadPeriod(from0) {
  const isDate = v => typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v);
  try {
    const x = JSON.parse(localStorage.getItem(PERIOD_KEY) || "null");
    const to = x?.to === "today" ? TODAY : x?.to;
    if (isDate(x?.from) && isDate(to) && x.from <= to && to <= TODAY) return { from: x.from, to };
  } catch (e) {}
  return { from: from0, to: TODAY };
}
function savePeriod() {
  try { localStorage.setItem(PERIOD_KEY, JSON.stringify({ from: PERIOD.from, to: PERIOD.to === TODAY ? "today" : PERIOD.to })); } catch (e) {}
}
// «кінець: до сьогодні» у моделях дистанційного навчання
const openDates = s => ({ ...s, remote: s.remote.map(m => ({ ...m, end: m.end === "today" ? TODAY : m.end })) });

/* ======================= кольори для предметів і класів ======================= */
const lvlLoss = p => p < 5 ? "good" : p <= 15 ? "mid" : "bad";
const stColor = lvl => `var(--${lvl})`;

/* однаковий шаблон блоку: заголовок → велике число → смуга → розбивка → примітка */
function statCard(id, o) {
  const tot = o.parts.reduce((a, x) => a + x.v, 0);
  $(id).innerHTML = `
    <div class="card-head"><div><h2>${o.title}</h2><p class="card-sub">${o.sub}</p></div></div>
    <div class="kpi"><b>${o.value}</b><small>${o.unit}</small></div>
    <div class="kpi-sub">${o.valueSub}</div>
    <div class="stack">${o.parts.map(x => x.v > 0 ? `<div style="flex:${x.v};background:${x.c}" data-tip="<b>${x.n}</b>${x.fmt(x.v)} ${x.u} · ${p1(pct(x.v, tot))}%"></div>` : "").join("")}</div>
    <div class="breakdown">${o.parts.map(x => `<div class="bd"><div class="k"><i class="swatch" style="background:${x.c}"></i>${x.n}</div><div class="val">${x.fmt(x.v)}</div><div class="pct">${x.u ? x.u + " · " : ""}${p1(pct(x.v, tot))}%</div></div>`).join("")}</div>`;
}

/* ======================= rendering ======================= */
let drawSeq = 0;
function showMessage(text) { $("no-classes").textContent = text; $("no-classes").hidden = false; $("report-grid").hidden = true; }
async function render() {
  const school = VIEW.mode === "school", subjM = VIEW.mode === "subjects", mine = VIEW.mode === "mine", seq = ++drawSeq;
  const ids = CLASSES.filter(c => curCls().includes(c.id)).map(c => c.id);
  const sids = subjM ? SUBJECTS.filter(n => VIEW.subjects.includes(n)) : [];
  const sTitle = sids.length === 1 ? "Статистика предмета" : "Статистика предметів";
  $("p-from").value = PERIOD.from; $("p-to").value = PERIOD.to;
  // нічого не вибрано — показуємо підказку замість звіту
  const noSubj = subjM && !sids.length, noCls = !school && !mine && !ids.length;
  if (noSubj || noCls) {
    document.body.classList.remove("busy");
    showMessage(noSubj ? "Предмет не вибрано. Знайдіть і виберіть один або кілька предметів у списку вгорі."
      : "Класи не вибрано. Виберіть один або кілька класів у списку вгорі.");
    $("title").innerHTML = subjM ? `${sTitle}<span class="title-sub">${noSubj ? "предмет не вибрано" : "класи не вибрано"}</span>`
      : `Статистика класів<span class="title-sub">класи не вибрано</span>`;
    return;
  }
  const part = { from: PERIOD.from, to: PERIOD.to, group: MINE.group, sex: MINE.sex,
    only: school || mine ? null : ids, subjects: subjM ? sids : null }, key = JSON.stringify(part);
  let R = reports.get(key);
  if (!R) {
    document.body.classList.add("busy");
    try { R = await loadReport("/api/my-report", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...part, settings: S, oblast: MINE.oblast, raion: MINE.raion, classes: MINE.classes, lessons: MINE.lessons }) }, key); }
    catch (e) { if (seq === drawSeq) { document.body.classList.remove("busy"); showMessage(e.message); } return; }
    if (seq !== drawSeq) return;   // поки сервер рахував, вибрали вже інше
  }
  document.body.classList.remove("busy");
  $("no-classes").hidden = true; $("report-grid").hidden = false;
  draw(R, ids, sids, sTitle);
}
function draw(R, ids, sids, sTitle) {
  const school = VIEW.mode === "school", subjM = VIEW.mode === "subjects", mine = VIEW.mode === "mine";
  const one = mine ? CLASSES[0] : CLASSES.find(c => c.id === ids[0]);
  const many = school || subjM || R.classes > 1;
  // заголовок в одному рядку, перелік класів (і предметів) — у наступному
  const MAXIDS = 10, idList = ids.length === CLASSES.length ? `усі класи (${ids.length})`
    : ids.length > MAXIDS ? `${ids.slice(0, MAXIDS).join(", ")} і ще ${ids.length - MAXIDS}` : ids.join(", ");
  const sList = sids.length === SUBJECTS.length ? "усі предмети" : sids.length <= 3 ? sids.join(", ") : `${sids.length} ${plural(sids.length, "предмет", "предмети", "предметів")}`;
  $("title").innerHTML = school ? "Загальна статистика"
    : mine ? "Мій розклад"
    : subjM ? `${sTitle}<span class="title-sub">${esc(sList)} · ${esc(idList)}</span>`
    : `${ids.length === 1 ? "Статистика класу" : "Статистика класів"}<span class="title-sub">${esc(idList)}</span>`;
  $("classes-card").hidden = !many || subjM;
  $("schedule-card").hidden = many;
  $("subjects-card").hidden = subjM && sids.length < 2;
  $("subjects-card").className = "card " + (many ? "span-6" : "span-5");
  $("subj-cls-card").hidden = $("subj-when-card").hidden = !subjM;
  $("subj-cls-card").className = "card " + ($("subjects-card").hidden ? "span-12" : "span-6");
  const place = [MINE.raion, MINE.oblast].filter(Boolean).join(", ");
  $("data-note").textContent = $("data-note").title = `${place} · тривоги до ${R.alertsUntil || "—"}`;
  // period
  $("period-days").textContent = `${R.learningDays} ${plural(R.learningDays, "навчальний день", "навчальні дні", "навчальних днів")}`;

  const hw = m => plural(m / 60, "година", "години", "годин") + " навчання";
  const unit = "год навчання";
  const T = R.T, A = R.alerts, Ls = R.L;

  // 1. навчальні години vs години під час тривоги
  statCard("b-time", {
    title: "Втрачено навчального часу",
    sub: "Скільки годин навчання з’їли тривоги",
    value: hrs(T.lost), unit: `${hw(T.lost)} з ${hrs(T.scheduled)}`,
    valueSub: `<b>${p1(pct(T.lost, T.scheduled))}%</b> усіх годин навчання · ≈ ${nf0.format(Math.round(T.lost / 45))} уроків по 45 хв`,
    parts: [
      { n: "Втрачено", v: T.lost, c: "var(--s-orange)", fmt: hrs, u: unit },
      { n: "Проведено", v: T.scheduled - T.lost, c: "var(--s-blue)", fmt: hrs, u: unit },
    ],
  });

  // 2. тривоги: у навчальний час / поза
  // на вкладці «Предмети» — тривоги під час уроків саме вибраних предметів
  const subjWord = sids.length === 1 ? "предмета" : "вибраних предметів";
  statCard("b-alerts", {
    title: "Тривоги за період",
    sub: subjM ? `Скільки тривог припало на уроки ${subjWord}` : "Скільки тривог припало на навчальний час",
    value: nf0.format(A.total), unit: "тривог",
    valueSub: `<b>${p1(pct(A.learn, A.total))}%</b> — під час уроків${subjM ? " " + subjWord : ""} · у середньому ${nf1.format(A.total / Math.max(1, R.d1 - R.d0 + 1))} на день`,
    parts: subjM ? [
      { n: `Під час уроків ${subjWord}`, v: A.learn, c: "var(--s-blue)", fmt: nf0.format, u: "" },
      { n: `Поза уроками ${subjWord}`, v: A.out, c: "var(--s-gray)", fmt: nf0.format, u: "" },
    ] : [
      { n: "У навчальний час", v: A.learn, c: "var(--s-blue)", fmt: nf0.format, u: "" },
      { n: "Поза навчальним часом", v: A.out, c: "var(--s-gray)", fmt: nf0.format, u: "" },
    ],
  });

  // 3. де діти провели час уроків
  statCard("b-where", {
    title: "Де діти провели час уроків",
    sub: subjM ? `Уроки ${sids.length === 1 ? "предмета" : "вибраних предметів"} · ${R.byCls.length} ${plural(R.byCls.length, "клас", "класи", "класів")}` : school ? `Сумарно по всіх ${R.classes} класах` : many ? `Сумарно по ${R.classes} вибраних ${plural(R.classes, "класу", "класах", "класах")}` : "Години уроків за розкладом",
    value: hrs(T.scheduled), unit: hw(T.scheduled),
    valueSub: `з них <b>${p1(pct(T.shelter + T.trans, T.scheduled))}%</b> — в укритті та на переходах`,
    parts: [
      { n: "У класі", v: T.classroom, c: "var(--s-blue)", fmt: hrs, u: "" },
      ...(T.online > 0 ? [{ n: "Дистанційно", v: T.online, c: "var(--s-aqua)", fmt: hrs, u: "" }] : []),
      ...(T.onlineAlert > 0 ? [{ n: "Дистанційно під час тривоги", v: T.onlineAlert, c: "var(--s-aqua-light)", fmt: hrs, u: "" }] : []),
      { n: "В укритті", v: T.shelter, c: "var(--s-orange)", fmt: hrs, u: "" },
      { n: "Перехід", v: T.trans, c: "var(--s-violet)", fmt: hrs, u: "" },
    ],
  });

  // 4. уроки
  statCard("b-lessons", {
    title: "Уроки",
    sub: subjM ? `Усі уроки ${sids.length === 1 ? "предмета" : "вибраних предметів"} за розкладом` : school ? "Усі уроки за розкладом у всіх класах" : many ? "Усі уроки за розкладом у вибраних класах" : "Усі уроки за розкладом",
    value: nf0.format(Ls.total), unit: "уроків",
    valueSub: `<b>${p1(pct(Ls.ok, Ls.total))}%</b> проведено повністю`,
    parts: [
      { n: "Не втрачено", v: Ls.ok, c: "var(--good)", fmt: nf0.format, u: "" },
      { n: "Втрачено частково", v: Ls.partial, c: "var(--mid)", fmt: nf0.format, u: "" },
      { n: "Втрачено повністю", v: Ls.full, c: "var(--bad)", fmt: nf0.format, u: "" },
    ],
  });

  // top lists
  // kind = "class" | "subject": рядок веде на статистику цього класу / предмета
  // список «Топ-5»; кнопка «Показати всі» розгортає його до повного (VIEW.showAll)
  const topList = (items, sub, kind) => {
    const key = kind === "class" ? "classes" : "subjects", all = VIEW.showAll[key], btn = document.querySelector(`[data-more="${key}"]`);
    btn.hidden = items.length <= 5;
    btn.textContent = all ? "Згорнути" : `Показати всі (${items.length})`;
    btn.setAttribute("aria-expanded", all);
    $(`top-${key}-title`).textContent = all
      ? (kind === "class" ? "Усі класи за освітніми втратами" : "Усі предмети за освітніми втратами")
      : (kind === "class" ? "Топ-5 класів за освітніми втратами" : "Топ-5 предметів за освітніми втратами");
    const shown = all ? items : items.slice(0, 5);
    const max = Math.max(1, ...shown.map(x => x.p));
    return shown.map((x, i) => { const lv = lvlLoss(x.p), key = x.id || x.name, what = kind === "class" ? "класу" : "предмета", plain = mine && kind === "subject"; return `
      <li ${plain ? "" : goAttrs(kind, key, `Відкрити статистику ${what} ${key}`)} data-tip="<b>${escT(x.name || x.id)}</b>Втрачено ${hrs1(x.lost)} год з ${hrs1(x.scheduled)} год · ${p1(x.p)}%${plain ? "" : `<br>Натисніть, щоб відкрити статистику ${what}`}">
        <span class="rank">${i + 1}</span>
        <span class="name">${esc(x.name || x.id)}<small>${sub(x)}</small></span>
        <span class="hbar"><span class="track"><span class="fill" style="width:${x.p / max * 100}%;background:${stColor(lv)}"></span></span><span class="val">${p1(x.p)}%</span></span>
      </li>`; }).join("") || `<li class="muted">Немає уроків у вибраному періоді</li>`;
  };
  $("top-subjects").innerHTML = topList(R.bySubj, x => `${hrs1(x.lost)} год · ${x.hit} з ${x.n} уроків`, "subject");
  if (!many) renderWeek(R, one);
  renderDay(R, many ? null : one);
  if (subjM) renderSubjectCards(R);
  if (many && !subjM) $("top-classes").innerHTML = topList(R.byCls, x => `${hrs1(x.lost)} год · ${x.hit} з ${x.n} уроків`, "class");

}

/* ======================= вкладка «Предмети» ======================= */
const goAttrs = (kind, key, label) => `data-go="${esc(key)}" data-kind="${kind}" role="link" tabindex="0" aria-label="${esc(label)}"`;
const MONTH_NAMES = ["Січень", "Лютий", "Березень", "Квітень", "Травень", "Червень", "Липень", "Серпень", "Вересень", "Жовтень", "Листопад", "Грудень"];
const DOW_NAME = ["", "Понеділок", "Вівторок", "Середа", "Четвер", "П’ятниця"];
const DOW_SHORT = ["", "Пн", "Вт", "Ср", "Чт", "Пт"];
const barFill = (p, max) => `<span class="bar"><i style="width:${max ? p / max * 100 : 0}%;background:${stColor(lvlLoss(p))}"></i></span>`;
// рядки-смужки: [{ label, lost, scheduled, n, hit, p, go? }]
function barRows(rows, cls = "") {
  if (!rows.length) return `<p class="muted" style="font-size:.82rem;margin:0">Немає уроків у вибраному періоді</p>`;
  const max = Math.max(1, ...rows.map(r => r.p));
  return `<div class="bars ${cls}">${rows.map(r => `<div class="brow" ${r.go || ""} data-tip="<b>${escT(r.tipName || r.label)}</b>Втрачено ${hrs1(r.lost)} год з ${hrs1(r.scheduled)} год · ${p1(r.p)}%<br>Зачеплено ${r.hit} з ${r.n} уроків${r.go ? "<br>Натисніть, щоб відкрити статистику класу" : ""}"><span>${esc(r.label)}</span>${barFill(r.p, max)}<span class="pv">${p1(r.p)}%</span></div>`).join("")}</div>`;
}
const rowsOf = (list, label) => list.map(a => ({ ...a, label: label(a.k) }));
// картки вкладки «Предмети»: втрати за класами + коли втрачається найбільше
function renderSubjectCards(R) {
  const byCls = R.byCls.map(r => ({ ...r, k: r.id, label: r.id, go: goAttrs("class", r.id, `Відкрити статистику класу ${r.id}`) }));
  const worst = byCls[0], best = byCls[byCls.length - 1];
  $("subj-cls-sub").textContent = (byCls.length > 1 ? `Найбільше втрачає ${worst.id} (${p1(worst.p)}%), найменше — ${best.id} (${p1(best.p)}%). ` : "")
    + "Натисніть на клас, щоб відкрити його статистику";
  $("subj-cls").innerHTML = barRows(byCls, byCls.length > 8 && $("subjects-card").hidden ? "two" : "");
  const W = R.when;
  $("when-idx").innerHTML = barRows(rowsOf(W.idx, k => `${k} урок`));
  $("when-dw").innerHTML = barRows(rowsOf(W.dw, k => DOW_SHORT[k]).map(r => ({ ...r, tipName: DOW_NAME[r.k] })));
  $("when-mon").innerHTML = barRows(rowsOf(W.mon, k => MONTH_NAMES[+k.slice(5, 7) - 1]));
}

/* ======================= розклад одного класу на тиждень ======================= */
const hhmm = m => { m = Math.floor(m + 1e-6); return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`; };
const ST_NAME = { ok: "Не втрачено", partial: "Втрачено частково", full: "Втрачено повністю", pending: "Ще немає даних" };
const slotName = x => x.subjects.join(" / ");   // паралельні групи — через «/»
const lostText = x => x.lost >= 1 ? `−${Math.round(x.lost)} хв` : "";
// парність тижня: відлік від тижня 1 вересня, за налаштуванням
function weekParity(d) {
  const y = +TODAY.slice(0, 4) - (+TODAY.slice(5, 7) < 8 ? 1 : 0), n = Math.round((monday(d) - monday(dayIdx(`${y}-09-01`))) / 7);
  return (n % 2 === 0) === (S.firstWeek === "odd") ? "непарний" : "парний";
}
function renderWeek(R, c) {
  const wMin = monday(R.d0), wMax = monday(R.d1);
  if (VIEW.week == null || VIEW.week < wMin || VIEW.week > wMax) VIEW.week = wMax;   // за замовчуванням — останній тиждень періоду
  const w0 = VIEW.week;
  $("wk-label").textContent = `${fmtDate(isoOf(w0)).slice(0, 5)} – ${fmtDate(isoOf(w0 + 4))}`;
  $("wk-sub").textContent = `Як пройшов кожен урок за розкладом · ${weekParity(w0)} тиждень`;
  document.querySelector('[data-wk="-1"]').disabled = w0 <= wMin;
  document.querySelector('[data-wk="1"]').disabled = w0 >= wMax;
  const DN = ["Пн", "Вт", "Ср", "Чт", "Пт"];
  const bells = Object.fromEntries(Object.values(R.days).flatMap(x => x.slots.map(s => [s.no, [s.start, s.end]])));
  const rows = Math.max(1, ...Object.values(R.days).flatMap(x => x.slots.map(s => s.no)));
  const cnt = { ok: 0, partial: 0, full: 0 };
  let html = `<div></div>`;
  for (let i = 0; i < 5; i++) { const d = w0 + i, day = R.days[d];
    const click = day ? ` data-day="${d}" role="button" tabindex="0" aria-label="Показати ${DN[i]} ${fmtDate(isoOf(d))} на часовій шкалі" data-tip="Натисніть, щоб побачити день на часовій шкалі"` : "";
    html += `<div class="wk-day${day && VIEW.day === d && VIEW.dayCls === c.id ? " sel" : ""}" style="grid-column:${i + 2};grid-row:1"${click}>${DN[i]}<small>${fmtDate(isoOf(d)).slice(0, 5)}</small>${day?.online ? `<span class="tag">дистанційно</span>` : ""}</div>`; }
  for (let no = 1; no <= rows; no++) html += `<div class="wk-n" style="grid-column:1;grid-row:${no + 1}"><b>${no}</b>${bells[no] ? hhmm(bells[no][0]) : ""}</div>`;
  for (let i = 0; i < 5; i++) {
    const d = w0 + i, day = R.days[d], col = `grid-column:${i + 2}`;
    if (!day) {
      const hol = S.holidays.find(h => d >= dayIdx(h.from) && d <= dayIdx(h.to));
      const why = d < R.d0 || d > R.d1 ? "Поза періодом аналізу" : hol ? esc(hol.name || "Канікули") : "Немає уроків або даних про тривоги";
      html += `<div class="wk-off" style="${col};grid-row:2 / span ${rows}">${why}</div>`; continue;
    }
    for (const x of day.slots) {
      const known = x.status !== "pending"; if (known) cnt[x.status]++;
      const det = !known ? "урок ще не закінчився або тривоги за цей час ще не завантажено"
        : (x.lost < 1 ? "без втрат" : `втрачено ${Math.round(x.lost)} хв з ${x.len}` + (day.online ? "" : ` (перехід ${Math.round(x.tr)}, укриття ${Math.round(x.sh)})`))
          + (x.shL >= 1 ? `<br>навчалися в укритті ${Math.round(x.shL)} хв (тривога почалася до уроків)` : "");
      html += `<div class="sl ${x.status}" style="${col};grid-row:${x.no + 1}" data-day="${d}" data-tip="<b>${escT(slotName(x))}</b>${hhmm(x.start)}–${hhmm(x.end)} · ${ST_NAME[x.status]}<br>${det}<br><i>Натисніть, щоб побачити день на часовій шкалі</i>">${esc(slotName(x))}${known && x.lost >= 1 ? `<small>${lostText(x)}</small>` : ""}</div>`;
    }
  }
  $("wk-grid").innerHTML = html;
  $("wk-legend").innerHTML = [["ok", "good", "Не втрачено"], ["partial", "mid", "Втрачено частково"], ["full", "bad", "Втрачено повністю"]]
    .map(([k, v, n]) => `<span><i style="background:var(--${v})"></i>${n} · <b>${cnt[k]}</b></span>`).join("");
}
$("schedule-card").addEventListener("click", e => {
  const day = e.target.closest("[data-day]");
  if (day) { openDay(+day.dataset.day); return; }
  const b = e.target.closest("[data-wk]"); if (!b || b.disabled) return;
  VIEW.week += 7 * +b.dataset.wk; render();
});
$("schedule-card").addEventListener("keydown", e => {
  const day = e.target.closest(".wk-day[data-day]");
  if (day && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); openDay(+day.dataset.day); }
});
function openDay(d) {
  VIEW.day = d; VIEW.dayCls = VIEW.mode === "mine" ? CLASSES[0].id : VIEW.classIds.length === 1 ? VIEW.classIds[0] : null;
  render(); $("tip").classList.remove("on");
  $("day-card").scrollIntoView({ behavior: "smooth", block: "start" });
}
$("day-close").addEventListener("click", () => { VIEW.day = null; render(); });
// ‹ › — попередній / наступний день з уроками в межах періоду; тиждень розкладу йде слідом
$("day-card").addEventListener("click", e => {
  const b = e.target.closest("[data-dstep]"); if (!b || b.disabled) return;
  const R = lastDayR; let d = VIEW.day + +b.dataset.dstep;
  while (d >= R.d0 && d <= R.d1 && !R.days[d]) d += +b.dataset.dstep;
  if (!R.days[d]) return;
  VIEW.day = d; VIEW.week = monday(d); render();
});

/* ======================= один день на часовій шкалі ======================= */
let lastDayR = null;
const DOW_FULL = ["Неділя", "Понеділок", "Вівторок", "Середа", "Четвер", "П’ятниця", "Субота"];
function renderDay(R, c) {
  const card = $("day-card"), d = VIEW.day;
  if (!c || d == null || VIEW.dayCls !== c.id || !R.days[d]) { card.hidden = true; return; }
  card.hidden = false; lastDayR = R;
  const { slots: lessons, segs, alerts, online } = R.days[d], recs = lessons.filter(x => x.status !== "pending");   // хвилини від півночі
  const L0 = lessons[0].start, L1 = lessons[lessons.length - 1].end;
  // шкала завжди з 08:30 до 16:00; тривоги й уроки за її межами обрізаються (край — пунктиром)
  const a0 = 8 * 60 + 30, a1 = 16 * 60;
  const near = alerts.filter(([a, b]) => a < a1 && b > a0);
  const X = m => (Math.min(a1, Math.max(a0, m)) - a0) / (a1 - a0) * 100;
  // позначки: 08:30 і кожна повна година до 16:00; вертикальні лінії сітки там само
  const marks = [a0]; for (let m = Math.ceil(a0 / 60) * 60; m <= a1; m += 60) if (m > a0) marks.push(m);
  const grid = marks.slice(1, -1).map(m => `<i class="tl-grid" style="left:${X(m)}%"></i>`).join("");
  const pos = (s, e) => `left:${X(s)}%;width:${X(e) - X(s)}%`;
  const when = m => m < 0 ? `${hhmm(m + 1440)} (${fmtDate(isoOf(d - 1)).slice(0, 5)})` : m >= 1440 ? `${hhmm(m - 1440)} (${fmtDate(isoOf(d + 1)).slice(0, 5)})` : hhmm(m);
  const dur = m => { m = Math.round(m); const h = Math.floor(m / 60); return h ? `${h} год ${m % 60} хв` : `${m} хв`; };

  $("day-title").textContent = `${DOW_FULL[dow(d)]}, ${fmtDate(isoOf(d))} · ${c.id}${online ? " · дистанційно" : ""}`;
  const lost = recs.reduce((s, x) => s + x.lost, 0), len = recs.reduce((s, x) => s + x.len, 0);
  const st = { ok: 0, partial: 0, full: 0 }; recs.forEach(x => st[x.status]++);
  const dayAlerts = alerts.filter(([a, b]) => a < 1440 && b > 0);
  // рахуємо лише тривоги, що припали на навчальний час класу (від початку першого до кінця останнього уроку)
  const learnAlerts = alerts.filter(([a, b]) => a < L1 && b > L0).length;
  $("day-sum").innerHTML = `<span>Тривог під час уроків: <b>${learnAlerts}</b></span><span>Втрачено: <b>${dur(lost)}</b> з ${dur(len)}</span>`
    + `<span>Уроки: <b>${st.ok}</b> без втрат · <b>${st.partial}</b> частково · <b>${st.full}</b> повністю</span>`;

  // доріжка 1: тривоги
  const ticks = marks.map(m => `<span class="tl-tick" style="left:${X(m)}%">${hhmm(m)}</span>`).join("");
  const aBlocks = near.map(([a, b]) => `<div class="tl-b alert${a < a0 ? " cut-l" : ""}${b > a1 ? " cut-r" : ""}" style="${pos(a, b)}"
      data-tip="<b>Тривога</b>${when(a)} – ${when(b)} · ${dur(b - a)}">${when(a)}–${when(b)}</div>`).join("");
  // доріжка 2: уроки
  const lBlocks = lessons.map(l => {
    if (l.end <= a0 || l.start >= a1) return "";
    return `<div class="tl-b ${l.status}${l.end > a1 ? " cut-r" : ""}" style="${pos(l.start, l.end)}"
      data-tip="<b>${l.no}. ${escT(slotName(l))}</b>${hhmm(l.start)}–${hhmm(l.end)} · ${ST_NAME[l.status]}${l.lost >= 1 ? `<br>втрачено ${Math.round(l.lost)} хв з ${l.len}` : ""}">${l.no}. ${esc(slotName(l))}<small>${hhmm(l.start)}–${hhmm(l.end)}${l.lost >= 1 ? ` · ${lostText(l)}` : ""}</small></div>`; }).join("");
  // доріжка 3: що робив клас — урок у класі / онлайн, а поверх нього перехід, укриття, навчання в укритті
  const KIND = online
    ? { shelter: ["var(--s-aqua-light)", S.remoteAlert === "yes" ? "Тривога (урок триває онлайн)" : "Тривога — урок зупинено"] }
    : { trans: ["var(--s-violet)", "Перехід"], shelter: ["var(--s-orange)", S.shelter === "yes" ? "В укритті (урок триває)" : "В укритті (урок зупинено)"],
        learn: ["var(--s-aqua)", "Навчання в укритті (тривога до початку уроків)"] };
  const base0 = online ? ["var(--s-aqua)", "Дистанційний урок"] : ["var(--s-blue)", "Урок у класі"];
  const act = lessons.map(l => `<div class="tl-b act" style="${pos(l.start, l.end)};background:${base0[0]}" data-tip="<b>${base0[1]}</b>${hhmm(l.start)}–${hhmm(l.end)}"></div>`).join("")
    + segs.map(([k, a, b]) => { if (b <= a || !KIND[k]) return "";
        return `<div class="tl-b act" style="${pos(a, b)};background:${KIND[k][0]}" data-tip="<b>${KIND[k][1]}</b>${when(a)} – ${when(b)} · ${dur(b - a)}"></div>`; }).join("");
  $("day-tl").innerHTML = `
    <div class="tl-row"><div></div><div class="tl-track axis">${ticks}</div></div>
    <div class="tl-row"><div class="tl-lab">Тривоги</div><div class="tl-track">${grid}${aBlocks}</div></div>
    <div class="tl-row"><div class="tl-lab">Уроки<small>за розкладом</small></div><div class="tl-track tall">${grid}${lBlocks}</div></div>
    <div class="tl-row"><div class="tl-lab">Що робив клас</div><div class="tl-track">${grid}${act}</div></div>`;
  const used = new Set(segs.map(s => s[0]));
  $("day-legend").innerHTML = [[base0[0], base0[1]], ...Object.entries(KIND).filter(([k]) => used.has(k)).map(([, v]) => v)]
    .map(([c, n]) => `<span><i style="background:${c}"></i>${n}</span>`).join("")
    + `<span><i style="background:var(--bad-bg);border:1px solid var(--bad)"></i>Тривога</span>`;
  // тривоги цього дня, що не потрапили на шкалу 08:30–16:00
  const far = dayAlerts.filter(([a, b]) => !(a < a1 && b > a0));
  $("day-note").hidden = !far.length;
  $("day-note").textContent = far.length ? `Інші тривоги цього дня, поза шкалою 08:30–16:00: ${far.map(([a, b]) => `${when(a)}–${when(b)}`).join(", ")}.` : "";
  // ‹ › неактивні на краях періоду
  const has = step => { let x = d + step; while (x >= R.d0 && x <= R.d1 && !R.days[x]) x += step; return !!R.days[x]; };
  card.querySelector('[data-dstep="-1"]').disabled = !has(-1);
  card.querySelector('[data-dstep="1"]').disabled = !has(1);
}

/* ======================= tooltip ======================= */
const tip = $("tip");
document.addEventListener("mousemove", e => {
  const el = e.target.closest("[data-tip]");
  if (!el) { tip.classList.remove("on"); return; }
  tip.innerHTML = el.getAttribute("data-tip");
  tip.classList.add("on");
  const w = tip.offsetWidth, h = tip.offsetHeight;
  let x = e.clientX + 14, yy = e.clientY + 14;
  if (x + w > innerWidth - 8) x = e.clientX - w - 14;
  if (yy + h > innerHeight - 8) yy = e.clientY - h - 14;
  tip.style.left = x + "px"; tip.style.top = yy + "px";
});

/* ======================= view switch ======================= */
const pick = $("class-pick"), pickBtn = $("class-pick-btn"), pickPop = $("class-pick-pop");
// вибір класів спільний для вкладок «Класи» і «Предмети», але кожна вкладка пам'ятає свій вибір
const curCls = () => VIEW.mode === "subjects" ? VIEW.subjCls : VIEW.classIds;
const setCls = v => { if (VIEW.mode === "subjects") VIEW.subjCls = v; else VIEW.classIds = v; };
function syncPick() {
  const ids = CLASSES.filter(c => curCls().includes(c.id)).map(c => c.id);
  pickBtn.firstElementChild.textContent = !ids.length ? "Виберіть класи" : ids.length === CLASSES.length ? "Усі класи" : ids.length <= 4 ? ids.join(", ") : `${ids.length} ${plural(ids.length, "клас", "класи", "класів")}`;
  $("class-pick-count").textContent = `· вибрано ${ids.length} з ${CLASSES.length}`;
  pickPop.querySelectorAll("[data-pq]").forEach(b => b.setAttribute("aria-pressed", groupIds(b.dataset.pq).every(id => ids.includes(id))));
  $("class-pick-chips").innerHTML = CLASSES.map(c => `<label class="cchip"><input type="checkbox" data-pc="${esc(c.id)}" ${ids.includes(c.id) ? "checked" : ""}><span>${esc(c.id)}</span></label>`).join("");
}
// швидкі групи класів; показуємо лише ті, що є в розкладі
const GROUPS = [["1-4", "1–4 класи", 1, 4], ["5-9", "5–9 класи", 5, 9], ["10-11", "10–11 класи", 10, 11]];
const usedGroups = () => GROUPS.filter(([, , a, b]) => CLASSES.some(c => c.grade >= a && c.grade <= b));
function groupIds(q) {
  const g = GROUPS.find(x => x[0] === q);
  return CLASSES.filter(c => !g || (c.grade >= g[2] && c.grade <= g[3])).map(c => c.id);
}
function setPickOpen(open) { pickPop.hidden = !open; pickBtn.setAttribute("aria-expanded", open); if (open) setSubjOpen(false); }
pickBtn.addEventListener("click", () => setPickOpen(pickPop.hidden));
document.addEventListener("click", e => { if (!pick.contains(e.target)) setPickOpen(false); if (!subjPick.contains(e.target)) setSubjOpen(false); });
document.addEventListener("keydown", e => {
  if (e.key !== "Escape") return;
  if (!pickPop.hidden) { setPickOpen(false); pickBtn.focus(); }
  if (!subjPop.hidden) { setSubjOpen(false); subjBtn.focus(); }
});
pickPop.addEventListener("change", e => {
  const id = e.target.dataset.pc; if (!id) return;
  setCls(e.target.checked ? [...curCls(), id] : curCls().filter(x => x !== id));
  syncPick(); render();
});
pickPop.addEventListener("click", e => {
  const q = e.target.closest("[data-pq]")?.dataset.pq; if (!q) return;
  // працює в обидві сторони: якщо вся група вже вибрана — знімає її, інакше додає до вибраних
  const grp = groupIds(q), cur = curCls(), on = grp.every(id => cur.includes(id));
  setCls(on ? cur.filter(id => !grp.includes(id)) : [...new Set([...cur, ...grp])]);
  syncPick(); render();
});

/* ---- вибір предметів з пошуком за назвою ---- */
const subjPick = $("subj-pick"), subjBtn = $("subj-pick-btn"), subjPop = $("subj-pick-pop"), subjSearch = $("subj-search");
const norm = t => t.toLowerCase().replace(/[’'ʼ`]/g, "'");
const foundSubjects = () => { const q = norm(subjSearch.value.trim()); return SUBJECTS.filter(n => !q || norm(n).includes(q)); };
function syncSubjPick() {
  const sel = SUBJECTS.filter(n => VIEW.subjects.includes(n)), found = foundSubjects(), q = subjSearch.value.trim();
  subjBtn.firstElementChild.textContent = !sel.length ? "Виберіть предмет" : sel.length === SUBJECTS.length ? "Усі предмети"
    : sel.length <= 2 ? sel.join(", ") : `${sel.length} ${plural(sel.length, "предмет", "предмети", "предметів")}`;
  $("subj-pick-count").textContent = `· вибрано ${sel.length} з ${SUBJECTS.length}`;
  const all = $("subj-all");
  all.textContent = q ? `Усі знайдені (${found.length})` : "Усі предмети";
  all.hidden = !found.length;
  all.setAttribute("aria-pressed", found.length > 0 && found.every(n => sel.includes(n)));
  // підсвічуємо збіг з пошуком
  const hl = n => { if (!q) return esc(n); const i = norm(n).indexOf(norm(q)); return esc(n.slice(0, i)) + "<mark>" + esc(n.slice(i, i + q.length)) + "</mark>" + esc(n.slice(i + q.length)); };
  $("subj-pick-list").innerHTML = found.map(n => { const w = SUBJ_CLASSES.get(n);
    return `<label class="sp-item"><input type="checkbox" data-ps="${esc(n)}" ${sel.includes(n) ? "checked" : ""}><span>${hl(n)}</span><small>${w} ${plural(w, "клас", "класи", "класів")}</small></label>`; }).join("")
    || `<div class="sp-empty">Нічого не знайдено за «${esc(q)}»</div>`;
}
function setSubjOpen(open) {
  subjPop.hidden = !open; subjBtn.setAttribute("aria-expanded", open);
  if (open) { setPickOpen(false); subjSearch.value = ""; syncSubjPick(); subjSearch.focus(); }
}
subjBtn.addEventListener("click", () => setSubjOpen(subjPop.hidden));
subjSearch.addEventListener("input", syncSubjPick);
// Enter у пошуку — вибрати / зняти перший знайдений предмет
subjSearch.addEventListener("keydown", e => { if (e.key !== "Enter") return; e.preventDefault();
  const n = foundSubjects()[0]; if (!n) return;
  VIEW.subjects = VIEW.subjects.includes(n) ? VIEW.subjects.filter(x => x !== n) : [...VIEW.subjects, n];
  syncSubjPick(); render(); });
subjPop.addEventListener("change", e => {
  const n = e.target.dataset.ps; if (!n) return;
  VIEW.subjects = e.target.checked ? [...VIEW.subjects, n] : VIEW.subjects.filter(x => x !== n);
  syncSubjPick(); render();
});
// «Усі предмети» / «Усі знайдені» — працює в обидві сторони, як групи класів
$("subj-all").addEventListener("click", () => {
  const found = foundSubjects(), on = found.every(n => VIEW.subjects.includes(n));
  VIEW.subjects = on ? VIEW.subjects.filter(n => !found.includes(n)) : [...new Set([...VIEW.subjects, ...found])];
  syncSubjPick(); render();
});
// клік по рядку в топ-5 класів (і на «Загальній статистиці», і на вкладці «Класи») відкриває статистику цього одного класу
function openClass(id) {
  VIEW.classIds = [id]; setMode("class");
  render();
  $("tip").classList.remove("on");
  scrollTo({ top: 0, behavior: "smooth" });
}
function setMode(mode) {
  VIEW.mode = mode;
  document.querySelectorAll("[data-mode]").forEach(x => x.setAttribute("aria-pressed", x.dataset.mode === mode));
  pick.hidden = mode === "school" || mode === "mine"; subjPick.hidden = mode !== "subjects";
  setPickOpen(false); setSubjOpen(false); syncPick(); syncSubjPick();
}
// відкрити вкладку «Предмети» з одним предметом; з вкладки «Класи» беремо її класи, інакше — усі
function openSubject(name) {
  if (VIEW.mode === "class" && VIEW.classIds.length) VIEW.subjCls = [...VIEW.classIds];
  else if (VIEW.mode === "school") VIEW.subjCls = CLASSES.map(c => c.id);
  VIEW.subjects = [name]; setMode("subjects"); render();
  $("tip").classList.remove("on");
  scrollTo({ top: 0, behavior: "smooth" });
}
// будь-який рядок з data-go (топ-5, список предметів, класи предмета) — клік або Enter/пробіл
const follow = el => el.dataset.kind === "subject" ? openSubject(el.dataset.go) : openClass(el.dataset.go);
document.addEventListener("click", e => { const el = e.target.closest("[data-go]"); if (el) follow(el); });
document.addEventListener("keydown", e => { const el = e.target.closest?.("[data-go]");
  if (el && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); follow(el); } });
document.querySelectorAll("[data-mode]").forEach(b => b.addEventListener("click", () => { setMode(b.dataset.mode); render(); }));
// «Показати всі» / «Згорнути»; після згортання повертаємо картку в поле зору
document.querySelectorAll("[data-more]").forEach(b => b.addEventListener("click", () => {
  const k = b.dataset.more; VIEW.showAll[k] = !VIEW.showAll[k]; render();
  const card = b.closest(".card"); if (!VIEW.showAll[k] && card.getBoundingClientRect().top < 0) card.scrollIntoView({ behavior: "smooth", block: "start" });
}));
$("theme").addEventListener("click", () => {
  const d = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", d);
  try { localStorage.setItem("theme", d); } catch (e) {}
});

/* ======================= завантажений розклад ======================= */
// один клас: { name, lessons, groups, sexes, group, sex }; уся школа: { name, classes }. oblast / raion — де ця школа.
// Живе лише у відкритій сторінці: ні сервер, ні браузер розклад не зберігають.
let MINE = null;
function setMine(x) {
  MINE = { group: "", sex: "", ...x };
  CLASSES = MINE.classes ? MINE.classes.map(c => ({ id: c.name, grade: c.grade })) : [{ id: "Мій розклад", grade: 0 }];
  for (const c of MINE.classes || []) for (const n of new Set(c.lessons.map(l => l[3]))) SUBJ_CLASSES.set(n, (SUBJ_CLASSES.get(n) || 0) + 1);
  SUBJECTS = [...SUBJ_CLASSES.keys()].sort((a, b) => a.localeCompare(b, "uk"));
  VIEW.subjCls = CLASSES.map(c => c.id);
  $("modes").hidden = $("modes-label").hidden = !MINE.classes;
  $("class-pick-quick").innerHTML = [["all", "Усі класи"], ...usedGroups()].map(([q, n]) => `<button type="button" data-pq="${q}">${n}</button>`).join("");
  setMode(MINE.classes ? "school" : "mine");
  syncMine();
}
function syncMine() {
  const options = (list, value) => list.map(([v, n]) => `<option value="${esc(v)}"${v === value ? " selected" : ""}>${esc(n)}</option>`).join("");
  const { groups = [], sexes = [] } = MINE;
  $("mine-group").innerHTML = options([["", "Усі групи"], ...groups.map(g => [g, `${g} група`])], MINE.group);
  $("mine-sex").innerHTML = options([["", "Усі"], ...sexes.map(x => [x.id, x.name])], MINE.sex);
  $("mine-group-field").hidden = !groups.length; $("mine-sex-field").hidden = !sexes.length;
}
for (const [id, key] of [["mine-group", "group"], ["mine-sex", "sex"]])
  $(id).addEventListener("change", e => { MINE[key] = e.target.value; VIEW.day = null; syncMine(); render(); });

/* ======================= period (праворуч від заголовка) ======================= */
let PRESETS = {};
function initPeriod(from0) {
  $("p-from").min = $("p-to").min = from0; $("p-from").max = $("p-to").max = TODAY;
  const ago = isoOf(dayIdx(TODAY) - 29);
  PRESETS = { year: [from0, TODAY], month: [ago < from0 ? from0 : ago, TODAY] };
  const options = [["year", `З ${+from0.slice(8)} вересня`], ["month", "Останні 30 днів"]];
  // кожен місяць від початку навчального року до поточного
  for (let y = +from0.slice(0, 4), m = +from0.slice(5, 7); `${y}-${String(m).padStart(2, "0")}` <= TODAY.slice(0, 7); m === 12 ? (y++, m = 1) : m++) {
    const key = `${y}-${String(m).padStart(2, "0")}`, end = `${key}-${String(new Date(Date.UTC(y, m, 0)).getUTCDate()).padStart(2, "0")}`;
    PRESETS[key] = [`${key}-01`, end > TODAY ? TODAY : end]; options.push([key, MONTH_NAMES[m - 1]]);
  }
  $("p-preset").insertAdjacentHTML("beforeend", options.map(([v, n]) => `<option value="${v}">${n}</option>`).join(""));
}
function setPeriod(from, to) {
  const ok = from && to && from <= to;
  $("p-from").setAttribute("aria-invalid", !ok); $("p-to").setAttribute("aria-invalid", !ok);
  $("period-err").hidden = ok;
  if (!ok) return;
  PERIOD = { from, to }; savePeriod(); render();
}
$("p-from").addEventListener("change", () => { $("p-preset").value = ""; setPeriod($("p-from").value, $("p-to").value); });
$("p-to").addEventListener("change", () => { $("p-preset").value = ""; setPeriod($("p-from").value, $("p-to").value); });
$("p-preset").addEventListener("change", e => { const P = PRESETS[e.target.value]; if (P) setPeriod(P[0], P[1]); });

/* ======================= settings drawer ======================= */
const dlg = $("settings");
let draft = null;
function openSettings() { draft = JSON.parse(JSON.stringify(S)); fillForm(); $("settings-err").hidden = true; dlg.showModal(); }
$("open-settings").onclick = openSettings;
$("close-settings").onclick = $("cancel-settings").onclick = () => dlg.close();
dlg.addEventListener("click", e => { if (e.target === dlg) dlg.close(); });

function periodRows(key) {
  const list = draft[key], host = $(key);
  if (!list.length) { host.innerHTML = `<div class="empty-list">${key === "holidays" ? "Канікул не додано" : "Онлайн-навчання не було"}</div>`; return; }
  host.innerHTML = list.map((p, i) => `
    <div class="period-item">
      <input aria-label="Назва" placeholder="Назва" value="${esc(p.name)}" data-k="${key}" data-i="${i}" data-f="name">
      <input type="date" aria-label="Початок" value="${p.from}" data-k="${key}" data-i="${i}" data-f="from">
      <input type="date" aria-label="Кінець" value="${p.to}" data-k="${key}" data-i="${i}" data-f="to">
      <button type="button" class="del" aria-label="Видалити" data-del="${key}" data-i="${i}"><svg width="16" height="16"><use href="#i-trash"/></svg></button>
    </div>`).join("");
}
function updateRule(i) {
  const R = draft.remote[i], el = document.querySelector(`[data-rule="${i}"]`); if (!el) return;
  el.querySelector("[data-w=inPerson]").textContent = dayWord(R.inPerson);
  el.querySelector("[data-w=remote]").textContent = dayWord(R.remote);
  el.querySelector("[data-count]").textContent = `· вибрано ${R.classes.length} з ${CLASSES.length}`;
}
function renderRules() {
  const host = $("remote");
  if (!draft.remote.length) { host.innerHTML = `<div class="empty-list">Дистанційного навчання не було — усі класи навчалися очно</div>`; return; }
  host.innerHTML = draft.remote.map((R, i) => `
    <div class="rule" data-rule="${i}">
      <div class="rule-head"><b>Модель ${i + 1}</b>
        <div style="display:flex;gap:.5rem;align-items:center">
          <button type="button" class="del" style="border:0;background:transparent;cursor:pointer;color:var(--ink-3)" aria-label="Видалити модель" data-rdel="${i}"><svg width="16" height="16"><use href="#i-trash"/></svg></button>
        </div></div>
      <div class="alt">
        <div class="field">Очно<div class="unit-wrap"><div class="stepper"><button type="button" data-r="${i}" data-rstep="inPerson" data-d="-1">−</button><input type="number" min="1" max="60" value="${R.inPerson}" data-r="${i}" data-rf="inPerson" aria-label="Очно"><button type="button" data-r="${i}" data-rstep="inPerson" data-d="1">+</button></div><span class="word" data-w="inPerson">${dayWord(R.inPerson)}</span></div></div>
        <span class="arrow">→</span>
        <div class="field">Дистанційно<div class="unit-wrap"><div class="stepper"><button type="button" data-r="${i}" data-rstep="remote" data-d="-1">−</button><input type="number" min="1" max="60" value="${R.remote}" data-r="${i}" data-rf="remote" aria-label="Дистанційно"><button type="button" data-r="${i}" data-rstep="remote" data-d="1">+</button></div><span class="word" data-w="remote">${dayWord(R.remote)}</span></div></div>
      </div>
      <div class="alt">
        <label class="field">Період з<input type="date" value="${R.start}" data-r="${i}" data-rf="start"></label>
        <span class="arrow">—</span>
        <label class="field">до<input type="date" value="${R.end}" data-r="${i}" data-rf="end"></label>
      </div>
      <div class="scope"${MINE.classes ? "" : " hidden"}>
        <span class="scope-label">Для яких класів <span class="muted" style="font-weight:500" data-count>· вибрано ${R.classes.length} з ${CLASSES.length}</span></span>
        <div class="quick"><button type="button" data-r="${i}" data-rq="all">Усі класи</button>${usedGroups().map(([q, n]) => `<button type="button" data-r="${i}" data-rq="${q}">+ ${n}</button>`).join("")}<button type="button" data-r="${i}" data-rq="none">Очистити</button></div>
        <div class="cchips">${CLASSES.map(c => `<label class="cchip"><input type="checkbox" data-r="${i}" data-rc="${esc(c.id)}" ${R.classes.includes(c.id) ? "checked" : ""}><span>${esc(c.id)}</span></label>`).join("")}</div>
      </div>
    </div>`).join("");
}
// канікули додаються по порядку навчального року: осінні → зимові → весняні → літні
const HOLIDAY_NAMES = ["Осінні канікули", "Зимові канікули", "Весняні канікули", "Літні канікули"];
function nextHolidayName(list) {
  const used = new Set(list.map(h => (h.name || "").trim().toLowerCase()));
  return HOLIDAY_NAMES.find(n => !used.has(n.toLowerCase())) || "Канікули";
}
const CHOICES = ["shelter", "remoteAlert", "morningChain", "firstWeek"];
function fillForm() {
  $("f-to-shelter").value = draft.toShelter; $("f-back").value = draft.back;
  for (const name of CHOICES) document.querySelectorAll(`input[name="${name}"]`).forEach(r => r.checked = r.value === draft[name]);
  // щоб легко перевірити парність: яким за цього вибору є поточний тиждень
  const now = weekParity(dayIdx(TODAY)), other = now === "парний" ? "непарний" : "парний", same = S.firstWeek === "odd";
  $("wk-now-odd").textContent = `Тоді цей тиждень — ${same ? now : other}.`;
  $("wk-now-even").textContent = `Тоді цей тиждень — ${same ? other : now}.`;
  periodRows("holidays"); renderRules();
}
$("settings-form").addEventListener("input", e => {
  const el = e.target;
  if (el.dataset.rf) { const R = draft.remote[+el.dataset.r];
    R[el.dataset.rf] = el.type === "number" ? Math.max(1, Math.min(60, +el.value || 1)) : el.value;
    updateRule(+el.dataset.r); return; }
  if (el.dataset.rc) { const R = draft.remote[+el.dataset.r], id = el.dataset.rc;
    R.classes = el.checked ? [...new Set([...R.classes, id])] : R.classes.filter(x => x !== id); updateRule(+el.dataset.r); return; }
  if (el.dataset.k) draft[el.dataset.k][+el.dataset.i][el.dataset.f] = el.value;
  else if (el.id === "f-to-shelter") draft.toShelter = Math.max(0, Math.min(30, +el.value || 0));
  else if (el.id === "f-back") draft.back = Math.max(0, Math.min(30, +el.value || 0));
  else if (CHOICES.includes(el.name)) draft[el.name] = el.value;
});
$("settings-form").addEventListener("click", e => {
  const del = e.target.closest("[data-del]"), add = e.target.closest("[data-add]"), st = e.target.closest("[data-step]");
  if (del) { draft[del.dataset.del].splice(+del.dataset.i, 1); periodRows(del.dataset.del); }
  if (add) { draft.holidays.push({ name: nextHolidayName(draft.holidays), from: "", to: "" }); periodRows("holidays"); }
  const rs = e.target.closest("[data-rstep]"), rq = e.target.closest("[data-rq]"), rd = e.target.closest("[data-rdel]");
  if (e.target.closest("[data-add-rule]")) { draft.remote.push({ inPerson: 5, remote: 5, start: $("p-from").min, end: TODAY, classes: CLASSES.map(c => c.id) }); renderRules(); }
  if (rd) { draft.remote.splice(+rd.dataset.rdel, 1); renderRules(); }
  if (rs) { const R = draft.remote[+rs.dataset.r], f = rs.dataset.rstep; R[f] = Math.max(1, Math.min(60, (+R[f] || 1) + +rs.dataset.d)); renderRules(); }
  if (rq) { const R = draft.remote[+rq.dataset.r], q = rq.dataset.rq;
    R.classes = q === "none" ? [] : [...new Set([...groupIds(q), ...R.classes])]; renderRules(); }
  if (st) { const inp = $(st.dataset.step); inp.value = Math.max(0, Math.min(30, (+inp.value || 0) + +st.dataset.d)); inp.dispatchEvent(new Event("input", { bubbles: true })); }
});
$("reset-settings").onclick = () => { draft = openDates(JSON.parse(JSON.stringify(DEFAULTS))); fillForm(); };
$("apply-settings").onclick = () => {
  const err = $("settings-err");
  const bad = msg => { err.textContent = msg; err.hidden = false; };
  for (const p of draft.holidays) if (!p.from || !p.to || p.from > p.to) return bad("Заповніть дати для всіх канікул (початок не пізніше кінця).");
  for (const [i, R] of draft.remote.entries()) {
    if (!R.start || !R.end || R.start > R.end) return bad(`Модель ${i + 1}: вкажіть період — дату початку і кінця (початок не пізніше кінця).`);
    if (!R.classes.length) return bad(`Модель ${i + 1}: виберіть хоча б один клас.`);
  }
  S = draft; reports.clear(); dlg.close(); render();   // налаштування теж живуть лише у сторінці
};

/* ======================= запуск ======================= */
async function start() {
  try {
    const meta = await api("/api/meta");
    TODAY = meta.today; DEFAULTS = meta.defaults; S = openDates(DEFAULTS);
    PERIOD = loadPeriod(meta.dataFrom); initPeriod(meta.dataFrom);
    setMine(JSON.parse($("mine-data").textContent));
  } catch (e) { showMessage(e.message); return; }
  render();
}
start();
