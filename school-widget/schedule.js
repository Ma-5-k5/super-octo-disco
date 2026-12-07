// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: deep-blue; icon-glyph: graduation-cap;

/*
 * 📚 Расписание уроков — виджет для iPhone (приложение Scriptable)
 *
 * Виджет показывает:
 *   • какой сейчас урок, кабинет и сколько осталось до конца (живой таймер);
 *   • когда будет перемена и сколько она длится;
 *   • какой урок следующий и сколько до звонка;
 *   • какие уроки ещё остались сегодня;
 *   • вечером и в выходные — какие уроки завтра / в понедельник;
 *   • режим каникул.
 *
 * Чтобы поменять расписание — запусти этот скрипт в Scriptable (кнопка ▶︎)
 * или нажми на виджет (если в его настройках выбрано «Run Script»).
 * Подробная инструкция — в README.md рядом с этим файлом.
 */

// ─────────────────────────── Константы ───────────────────────────

const STORAGE_FILE = "school-schedule.json";
const SCHOOL_DAYS = 6; // Пн–Сб (воскресенье всегда выходной)

const DAYS = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"];
const DAYS_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
const DAYS_ON = ["в понедельник", "во вторник", "в среду", "в четверг", "в пятницу", "в субботу", "в воскресенье"];
const MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"];

// Цвета фона виджета (градиент) для каждого состояния.
const PALETTE = {
  lesson: ["#3B5BDB", "#6741D9"], // идёт урок
  break: ["#0B9A6D", "#0C8599"], // перемена
  before: ["#F76707", "#E03131"], // утро, уроки ещё не начались
  after: ["#5F3DC4", "#364FC7"], // уроки закончились
  free: ["#C2255C", "#6741D9"], // выходной
  vacation: ["#E64980", "#F76707"], // каникулы
  empty: ["#495057", "#212529"], // расписание пустое
};

// ─────────────────────────── Расписание по умолчанию ───────────────────────────
// Уроки по 45 минут с 8:15, большие перемены (15 мин) после 3-го и 5-го урока.

function sampleData() {
  return {
    version: 1,
    sample: true, // true = расписание ещё не меняли в меню
    theme: "color",
    vacation: null,
    bells: [
      { start: "08:15", end: "09:00" },
      { start: "09:05", end: "09:50" },
      { start: "09:55", end: "10:40" }, // потом большая перемена
      { start: "10:55", end: "11:40" },
      { start: "11:45", end: "12:30" }, // потом большая перемена
      { start: "12:45", end: "13:30" },
    ],
    days: [
      // Понедельник — Երկուշաբթի
      ["Մաթեմատիկա", "ԹԳՀԳ", "Մայրենի", "Մայրենի", "Բնություն", "Անգլերեն"],
      // Вторник — Երեքշաբթի
      ["Ֆիզկուլտուրա", "Մայրենի", "Անգլերեն", "Ռուսաց լեզու", "Մաթեմատիկա", "Առողջ ապրելակերպ"],
      // Среда — Չորեքշաբթի
      ["Մաթեմատիկա", "Իմ հայրենիք", "Մայրենի", "Մայրենի", "Տեխնոլոգիա", "Անգլերեն"],
      // Четверг — Հինգշաբթի
      ["Բնություն", "Երաժշտություն", "Ռուսաց լեզու", "Մայրենի", "Մաթեմատիկա", "Իմ հայրենիք"],
      // Пятница — Ուրբաթ
      ["Ռուսաց լեզու", "Անգլերեն", "Ֆիզկուլտուրա", "Մաթեմատիկա", "Կերպարվեստ", "Մայրենի"],
      // Суббота
      [],
    ],
  };
}

// ─────────────────────────── Мелкие помощники ───────────────────────────

const pad = (n) => String(n).padStart(2, "0");

// "8:30", "08.30", "8 30", "830", "8" → минуты от полуночи (или null)
function parseTime(value) {
  if (value == null) return null;
  const s = String(value).trim();
  let m = s.match(/^(\d{1,2})\s*[:.,\-\s]\s*(\d{2})$/) || s.match(/^(\d{1,2})(\d{2})$/);
  if (!m) {
    const h = s.match(/^(\d{1,2})$/);
    if (!h) return null;
    m = [s, h[1], "00"];
  }
  const h = Number(m[1]);
  const min = Number(m[2]);
  if (h > 23 || min > 59) return null;
  return h * 60 + min;
}

const fmtMin = (min) => `${pad(Math.floor(min / 60))}:${pad(min % 60)}`;
const hm = (d) => `${d.getHours()}:${pad(d.getMinutes())}`; // 8:30
const hm2 = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`; // 08:30
const startOfDay = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const atMinutes = (day, min) => new Date(day.getFullYear(), day.getMonth(), day.getDate(), Math.floor(min / 60), min % 60);
const dayDiff = (from, to) => Math.round((startOfDay(to) - startOfDay(from)) / 86400000);
const weekday = (d) => (d.getDay() + 6) % 7; // Пн = 0 … Вс = 6
const capitalize = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);
const joinDot = (...parts) => parts.filter(Boolean).join(" · ");
const isoDay = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const dmy = (d) => `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`;
const dayMonth = (d) => `${d.getDate()} ${MONTHS[d.getMonth()]}`;

function plural(n, one, few, many) {
  const n10 = n % 10;
  const n100 = n % 100;
  if (n10 === 1 && n100 !== 11) return one;
  if (n10 >= 2 && n10 <= 4 && (n100 < 12 || n100 > 14)) return few;
  return many;
}
const lessonsWord = (n) => `${n} ${plural(n, "урок", "урока", "уроков")}`;
const daysWord = (n) => `${n} ${plural(n, "день", "дня", "дней")}`;

function duration(ms) {
  const m = Math.round(ms / 60000);
  if (m < 60) return `${m} мин`;
  const h = Math.floor(m / 60);
  const r = m % 60;
  return r ? `${h} ч ${r} мин` : `${h} ч`;
}

// "214" → "каб. 214", "Спортзал" → "Спортзал"
const roomText = (room) => (!room ? "" : /^\d/.test(room) ? `каб. ${room}` : room);

// "29.12.2026", "29.12", "29/12/26", "2026-12-29" → Date (или null)
function parseDay(value, fallbackYear) {
  const s = String(value || "").trim();
  let y;
  let mo;
  let d;
  let m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
  if (m) {
    [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  } else {
    m = s.match(/^(\d{1,2})[.\/\-\s](\d{1,2})(?:[.\/\-\s](\d{2,4}))?$/);
    if (!m) return null;
    [d, mo] = [Number(m[1]), Number(m[2])];
    y = m[3] ? Number(m[3]) : fallbackYear;
    if (y < 100) y += 2000;
  }
  const date = new Date(y, mo - 1, d);
  if (date.getMonth() !== mo - 1 || date.getDate() !== d) return null;
  return date;
}

// "сегодня", "завтра", "в понедельник", "12 января"
function relDay(date, now) {
  const diff = dayDiff(now, date);
  if (diff === 0) return "сегодня";
  if (diff === 1) return "завтра";
  if (diff === 2) return "послезавтра";
  if (diff > 0 && diff < 7) return DAYS_ON[weekday(date)];
  return dayMonth(date);
}

// Заголовок списка уроков другого дня: "Завтра", "Понедельник", "Пн, 12 января"
function dayHeader(date, now) {
  const diff = dayDiff(now, date);
  if (diff === 1) return "Завтра";
  if (diff === 2) return "Послезавтра";
  if (diff > 0 && diff < 7) return DAYS[weekday(date)];
  return `${DAYS_SHORT[weekday(date)]}, ${dayMonth(date)}`;
}

// ─────────────────────────── Данные ───────────────────────────

function cleanSlot(slot) {
  if (!slot) return null;
  if (typeof slot === "string") slot = { subject: slot };
  const subject = String(slot.subject || "").trim();
  if (!subject) return null;
  return { subject, room: String(slot.room || "").trim() };
}

// Сортирует звонки по времени и переставляет уроки во всех днях так же.
function sortBells(data) {
  const order = data.bells.map((_, i) => i).sort((a, b) => parseTime(data.bells[a].start) - parseTime(data.bells[b].start));
  data.bells = order.map((i) => data.bells[i]);
  data.days = data.days.map((slots) => order.map((i) => slots[i] || null));
}

// Приводит любые данные (из файла или из буфера обмена) к правильному виду.
function sanitize(raw) {
  const src = raw && typeof raw === "object" ? raw : {};
  const keep = [];
  const bells = [];
  (Array.isArray(src.bells) ? src.bells : []).forEach((b, i) => {
    const s = parseTime(b && b.start);
    let e = parseTime(b && b.end);
    if (s == null) return;
    if (e == null || e <= s) e = Math.min(s + 45, 23 * 60 + 59);
    keep.push(i);
    bells.push({ start: fmtMin(s), end: fmtMin(e) });
  });
  const days = [];
  for (let d = 0; d < SCHOOL_DAYS; d++) {
    const slots = Array.isArray(src.days) && Array.isArray(src.days[d]) ? src.days[d] : [];
    days.push(keep.map((i) => cleanSlot(slots[i])));
  }
  let vacation = null;
  if (src.vacation && parseDay(src.vacation.from) && parseDay(src.vacation.to)) {
    vacation = { from: isoDay(parseDay(src.vacation.from)), to: isoDay(parseDay(src.vacation.to)) };
  }
  const data = {
    version: 1,
    sample: !!src.sample,
    theme: src.theme === "system" ? "system" : "color",
    vacation,
    bells,
    days,
  };
  sortBells(data);
  return data;
}

function storage() {
  const fm = FileManager.local();
  return { fm, path: fm.joinPath(fm.documentsDirectory(), STORAGE_FILE) };
}

function loadData() {
  const { fm, path } = storage();
  if (fm.fileExists(path)) {
    try {
      const stored = JSON.parse(fm.readString(path));
      // Расписание ни разу не меняли — берём свежее расписание по умолчанию из скрипта.
      if (!stored || !stored.sample) return sanitize(stored);
    } catch (e) {
      console.error(`Не получилось прочитать расписание: ${e}`);
      return sanitize(sampleData());
    }
  }
  const data = sanitize(sampleData());
  saveData(data);
  return data;
}

function saveData(data) {
  const { fm, path } = storage();
  fm.writeString(path, JSON.stringify(data));
}

// ─────────────────────────── Логика расписания ───────────────────────────

function inVacation(data, date) {
  const v = data.vacation;
  if (!v) return false;
  const from = parseDay(v.from);
  const to = parseDay(v.to);
  if (!from || !to) return false;
  const day = startOfDay(date);
  return day >= from && day <= to;
}

function lessonsOn(data, day) {
  const d = weekday(day);
  if (d >= SCHOOL_DAYS) return [];
  const slots = data.days[d] || [];
  const list = [];
  data.bells.forEach((b, i) => {
    const slot = slots[i];
    if (!slot) return;
    list.push({
      num: i + 1,
      subject: slot.subject,
      room: slot.room,
      start: atMinutes(day, parseTime(b.start)),
      end: atMinutes(day, parseTime(b.end)),
    });
  });
  return list.sort((a, b) => a.start - b.start);
}

function hasAnyLessons(data) {
  return data.days.some((slots) => slots.some(Boolean));
}

function findNextSchoolDay(data, now) {
  for (let i = 1; i <= 200; i++) {
    const day = addDays(now, i);
    if (inVacation(data, day)) continue;
    const lessons = lessonsOn(data, day);
    if (lessons.length) return { date: day, lessons };
  }
  return null;
}

// Что происходит прямо сейчас.
function computeState(data, now) {
  const st = { now, kind: "free", today: [], idx: -1, current: null, next: null, nextDay: null };
  if (inVacation(data, now)) {
    st.kind = "vacation";
  } else {
    const t = lessonsOn(data, now);
    st.today = t;
    if (!t.length) {
      st.kind = "free";
    } else if (now < t[0].start) {
      Object.assign(st, { kind: "before", idx: 0, next: t[0] });
    } else if (now >= t[t.length - 1].end) {
      st.kind = "after";
    } else {
      const ci = t.findIndex((l) => now >= l.start && now < l.end);
      const ni = t.findIndex((l) => l.start > now);
      if (ci >= 0) Object.assign(st, { kind: "lesson", idx: ci, current: t[ci], next: t[ci + 1] || null });
      else if (ni >= 0) Object.assign(st, { kind: "break", idx: ni, next: t[ni] });
      else st.kind = "after";
    }
  }
  if (st.kind === "vacation" || st.kind === "free" || st.kind === "after") {
    st.nextDay = findNextSchoolDay(data, now);
    if (!st.nextDay && st.kind !== "vacation" && !hasAnyLessons(data)) st.kind = "empty";
  }
  return st;
}

// Когда виджету стоит обновиться: ближайший звонок или полночь.
function nextRefresh(st) {
  const times = [addDays(st.now, 1)];
  st.today.forEach((l) => times.push(l.start, l.end));
  const future = times.filter((d) => d > st.now).sort((a, b) => a - b);
  return new Date(future[0].getTime() + 1000);
}

// Всё, что нужно нарисовать, в виде готовых строк.
function buildView(st, data) {
  const n = st.today.length;
  const v = { kind: st.kind, icon: "book.fill", label: "", title: "", room: "", when: "", timer: null, info: "", infoIcon: "", list: [], listTitle: "", listEmpty: "", inline: "", circle: "", rect3: "", remaining: "" };

  if (st.kind === "lesson") {
    const c = st.current;
    const nx = st.next;
    Object.assign(v, {
      icon: "book.fill",
      label: `Урок ${st.idx + 1} из ${n}`,
      title: c.subject,
      room: roomText(c.room),
      when: `${hm(c.start)}–${hm(c.end)}`,
      timer: { label: nx ? "до перемены" : "до конца уроков", date: c.end },
      info: nx ? `Перемена в ${hm(c.end)} · ${duration(nx.start - c.end)}` : "Последний урок!",
      infoIcon: nx ? "cup.and.saucer.fill" : "flag.checkered",
      listTitle: "Дальше",
      list: st.today.slice(st.idx + 1),
      listEmpty: "Это последний урок — потом домой!",
      inline: `${c.subject} до ${hm(c.end)}`,
      circle: hm(c.end),
      rect3: nx ? `Дальше: ${nx.subject}` : "Последний урок!",
      remaining: `осталось ${lessonsWord(n - st.idx)}`,
    });
  } else if (st.kind === "break") {
    const nx = st.next;
    Object.assign(v, {
      icon: "cup.and.saucer.fill",
      label: "Перемена",
      title: nx.subject,
      room: roomText(nx.room),
      when: `урок ${st.idx + 1} из ${n}`,
      timer: { label: "до звонка", date: nx.start },
      info: `Звонок в ${hm(nx.start)}`,
      infoIcon: "bell.fill",
      listTitle: "Потом",
      list: st.today.slice(st.idx + 1),
      listEmpty: "Это последний урок — потом домой!",
      inline: `Перемена · ${nx.subject} в ${hm(nx.start)}`,
      circle: hm(nx.start),
      rect3: `Перемена · урок в ${hm(nx.start)}`,
      remaining: `осталось ${lessonsWord(n - st.idx)}`,
    });
  } else if (st.kind === "before") {
    const f = st.next;
    const last = st.today[n - 1];
    Object.assign(v, {
      icon: "sunrise.fill",
      label: "Первый урок",
      title: f.subject,
      room: roomText(f.room),
      when: `в ${hm(f.start)}`,
      timer: { label: "до начала", date: f.start },
      info: `Сегодня ${lessonsWord(n)} · до ${hm(last.end)}`,
      infoIcon: "calendar",
      listTitle: "Потом",
      list: st.today.slice(1),
      listEmpty: "Сегодня всего один урок",
      inline: `${f.subject} в ${hm(f.start)}`,
      circle: hm(f.start),
      rect3: `Первый урок в ${hm(f.start)}`,
      remaining: `сегодня ${lessonsWord(n)}`,
    });
  } else if (st.kind === "empty") {
    Object.assign(v, {
      icon: "square.and.pencil",
      label: "Расписание",
      title: "Пока пусто",
      when: "Нажми, чтобы заполнить",
      info: "Открой скрипт в Scriptable",
      infoIcon: "hand.tap.fill",
      inline: "Расписание пустое",
      circle: "—",
    });
  } else {
    // after / free / vacation — показываем следующий учебный день
    const nd = st.nextDay;
    if (st.kind === "after") Object.assign(v, { icon: "house.fill", label: "Уроки закончились", remaining: "на сегодня всё" });
    if (st.kind === "free") Object.assign(v, { icon: "moon.stars.fill", label: "Выходной" });
    if (nd) {
      const k = nd.lessons.length;
      const f = nd.lessons[0];
      const l = nd.lessons[k - 1];
      const rel = relDay(nd.date, st.now);
      Object.assign(v, {
        title: capitalize(rel),
        when: `${lessonsWord(k)} · ${hm(f.start)}–${hm(l.end)}`,
        info: `Первый — ${f.subject}`,
        infoIcon: "backpack.fill",
        listTitle: dayHeader(nd.date, st.now),
        list: nd.lessons,
        inline: `${capitalize(rel)} в ${hm(f.start)} · ${f.subject}`,
        circle: hm(f.start),
      });
    } else {
      Object.assign(v, { title: "Уроков нет", when: "Расписание пустое", inline: "Уроков нет", circle: "—" });
    }
    if (st.kind === "vacation") {
      const to = parseDay(data.vacation.to);
      const left = dayDiff(st.now, to) + 1;
      Object.assign(v, {
        icon: "sun.max.fill",
        label: "Каникулы",
        title: `Ещё ${daysWord(left)}`,
        when: `отдыхаем по ${dayMonth(to)}`,
        info: nd ? `В школу ${relDay(nd.date, st.now)}` : "Отдыхай!",
        infoIcon: "backpack.fill",
        inline: `Каникулы · ещё ${daysWord(left)}`,
        circle: String(left),
      });
    }
  }
  return v;
}

// ─────────────────────────── Виджет ───────────────────────────

function makeTheme(data, kind, param) {
  const [a, b] = PALETTE[kind] || PALETTE.empty;
  let mode = data.theme;
  const p = String(param || "").toLowerCase();
  if (p.includes("сист") || p.includes("system")) mode = "system";
  if (p.includes("цвет") || p.includes("color")) mode = "color";

  if (mode === "system") {
    return {
      bg: Color.dynamic(new Color("#FFFFFF"), new Color("#1C1C1E")),
      fg: Color.dynamic(new Color("#111114"), new Color("#FFFFFF")),
      fg2: Color.dynamic(new Color("#6C6C72"), new Color("#A5A5AD")),
      fg3: Color.dynamic(new Color("#B4B4BA"), new Color("#5C5C63")),
      accent: Color.dynamic(new Color(a), new Color(b)),
      card: Color.dynamic(new Color("#000000", 0.05), new Color("#FFFFFF", 0.08)),
      highlight: Color.dynamic(new Color(a, 0.14), new Color(b, 0.35)),
    };
  }
  const g = new LinearGradient();
  g.colors = [new Color(a), new Color(b)];
  g.locations = [0, 1];
  g.startPoint = new Point(0, 0);
  g.endPoint = new Point(1, 1);
  return {
    gradient: g,
    fg: Color.white(),
    fg2: new Color("#FFFFFF", 0.78),
    fg3: new Color("#FFFFFF", 0.45),
    accent: new Color("#FFFFFF", 0.9),
    card: new Color("#FFFFFF", 0.16),
    highlight: new Color("#FFFFFF", 0.24),
  };
}

function hstack(parent) {
  const s = parent.addStack();
  s.layoutHorizontally();
  s.centerAlignContent();
  return s;
}

function vstack(parent) {
  const s = parent.addStack();
  s.layoutVertically();
  return s;
}

function addLabel(parent, str, font, color, lines = 1, scale = 1) {
  const t = parent.addText(str);
  t.font = font;
  t.textColor = color;
  t.lineLimit = lines;
  if (scale < 1) t.minimumScaleFactor = scale;
  return t;
}

// Строка текста, прижатая влево.
function addLine(parent, str, font, color, lines = 1, scale = 1) {
  const r = hstack(parent);
  addLabel(r, str, font, color, lines, scale);
  r.addSpacer();
  return r;
}

function addSymbol(parent, name, size, color) {
  let sym = SFSymbol.named(name);
  if (!sym || !sym.image) sym = SFSymbol.named("circle.fill");
  sym.applyFont(Font.semiboldSystemFont(size));
  const img = parent.addImage(sym.image);
  const s = sym.image.size;
  const ratio = s && s.height ? s.width / s.height : 1;
  img.imageSize = new Size(size * ratio, size);
  img.tintColor = color;
  return img;
}

// Живой таймер: iOS сам отсчитывает секунды, виджету не нужно обновляться.
function addTimer(parent, date, font, color, alignRight = false) {
  const t = parent.addDate(date);
  t.applyTimerStyle();
  t.font = font;
  t.textColor = color;
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.6;
  if (alignRight) t.rightAlignText();
  else t.leftAlignText();
  return t;
}

function addHeader(parent, v, th, size) {
  const r = hstack(parent);
  addSymbol(r, v.icon, size, th.accent);
  r.addSpacer(4);
  addLabel(r, v.label.toUpperCase(), Font.boldSystemFont(size), th.accent, 1, 0.7);
  r.addSpacer();
}

function addInfo(parent, v, th, size) {
  if (!v.info) return;
  const r = hstack(parent);
  if (v.infoIcon) {
    addSymbol(r, v.infoIcon, size, th.fg2);
    r.addSpacer(4);
  }
  addLabel(r, v.info, Font.semiboldSystemFont(size), th.fg, 1, 0.7);
  r.addSpacer();
}

// Размер шрифта списка: чем больше уроков, тем мельче, чтобы влезли все.
const listFontSize = (count) => (count <= 5 ? 12 : count === 6 ? 11 : 10);

// Список уроков «время  предмет». Показывает все уроки (до max штук).
function addList(parent, v, th, max) {
  addLine(parent, v.listTitle.toUpperCase(), Font.boldSystemFont(10), th.fg2);
  parent.addSpacer(4);
  const items = v.list;
  if (!items.length) {
    addLine(parent, v.listEmpty || "Больше уроков нет", Font.semiboldSystemFont(12), th.fg, 3, 0.8);
    return;
  }
  const shown = items.length > max ? items.slice(0, max - 1) : items;
  const size = listFontSize(shown.length);
  shown.forEach((l, i) => {
    if (i) parent.addSpacer(shown.length <= 5 ? 3 : 1);
    const r = hstack(parent);
    addLabel(r, hm2(l.start), Font.mediumMonospacedSystemFont(size - 1), th.fg2);
    r.addSpacer(6);
    addLabel(r, l.subject, Font.semiboldSystemFont(size), th.fg, 1, 0.7);
    r.addSpacer();
  });
  if (items.length > shown.length) {
    parent.addSpacer(3);
    addLine(parent, `и ещё ${lessonsWord(items.length - shown.length)}`, Font.mediumSystemFont(11), th.fg2);
  }
}

// Подробный список уроков дня (для большого виджета).
function addDayList(parent, lessons, st, th, max, isToday) {
  let from = 0;
  if (lessons.length > max) {
    from = Math.min(Math.max(0, st.idx - 1), lessons.length - max);
  }
  lessons.slice(from, from + max).forEach((l, k) => {
    const i = from + k;
    const past = isToday && st.now >= l.end;
    const active = isToday && i === st.idx;
    const c1 = past ? th.fg3 : th.fg;
    const c2 = past ? th.fg3 : th.fg2;
    const r = hstack(parent);
    r.setPadding(3, 6, 3, 6);
    r.cornerRadius = 8;
    if (active) r.backgroundColor = th.highlight;
    const num = r.addStack();
    num.size = new Size(16, 0);
    addLabel(num, String(l.num), Font.boldRoundedSystemFont(12), c2);
    r.addSpacer(4);
    addLabel(r, `${hm2(l.start)}`, Font.mediumMonospacedSystemFont(12), c2);
    r.addSpacer(10);
    addLabel(r, l.subject, Font.semiboldSystemFont(13), c1, 1, 0.75);
    r.addSpacer();
    if (l.room) addLabel(r, roomText(l.room), Font.mediumSystemFont(11), c2, 1, 0.8);
    parent.addSpacer(1);
  });
}

// Маленький виджет вечером / в выходной: все уроки следующего дня по номерам.
function renderSmallDayList(w, v, th) {
  w.setPadding(12, 14, 10, 14);
  addHeader(w, v, th, 10);
  w.addSpacer(2);
  const lessons = v.list;
  const t = hstack(w);
  addLabel(t, v.title, Font.boldRoundedSystemFont(17), th.fg, 1, 0.6);
  t.addSpacer(4);
  addLabel(t, `с ${hm(lessons[0].start)}`, Font.semiboldSystemFont(10), th.fg2);
  t.addSpacer();
  w.addSpacer(4);
  const shown = lessons.length > 7 ? lessons.slice(0, 6) : lessons;
  const size = listFontSize(shown.length);
  shown.forEach((l, i) => {
    if (i && shown.length <= 5) w.addSpacer(2);
    const r = hstack(w);
    const num = r.addStack();
    num.size = new Size(size + 2, 0);
    addLabel(num, String(l.num), Font.boldRoundedSystemFont(size), th.fg2);
    r.addSpacer(4);
    addLabel(r, l.subject, Font.semiboldSystemFont(size), th.fg, 1, 0.7);
    r.addSpacer();
  });
  if (lessons.length > shown.length) addLine(w, `и ещё ${lessonsWord(lessons.length - shown.length)}`, Font.mediumSystemFont(10), th.fg2);
  w.addSpacer();
}

function renderSmall(w, v, th) {
  if (!v.timer && v.list.length && v.kind !== "vacation") return renderSmallDayList(w, v, th);
  w.setPadding(14, 14, 12, 14);
  addHeader(w, v, th, 11);
  w.addSpacer(3);
  addLine(w, v.title, Font.boldRoundedSystemFont(20), th.fg, 1, 0.55);
  const sub = v.timer ? joinDot(v.room, v.kind === "lesson" ? "" : v.when) : v.when;
  if (sub) addLine(w, sub, Font.mediumSystemFont(11), th.fg2, 1, 0.7);
  w.addSpacer();
  if (v.timer) {
    addLine(w, v.timer.label, Font.semiboldSystemFont(11), th.fg2);
    addTimer(w, v.timer.date, Font.boldRoundedSystemFont(28), th.fg);
    addInfo(w, v, th, 10);
  } else {
    addInfo(w, v, th, 11);
  }
}

function renderMedium(w, v, th) {
  w.setPadding(14, 14, 14, 14);
  const row = w.addStack();
  row.layoutHorizontally();

  const left = vstack(row);
  addHeader(left, v, th, 11);
  left.addSpacer(3);
  addLine(left, v.title, Font.boldRoundedSystemFont(22), th.fg, 1, 0.55);
  const sub = joinDot(v.room, v.when);
  if (sub) addLine(left, sub, Font.mediumSystemFont(12), th.fg2, 1, 0.7);
  left.addSpacer();
  if (v.timer) {
    addLine(left, v.timer.label, Font.semiboldSystemFont(11), th.fg2);
    addTimer(left, v.timer.date, Font.boldRoundedSystemFont(30), th.fg);
  }
  addInfo(left, v, th, 11);

  row.addSpacer(10);

  const right = vstack(row);
  right.size = new Size(150, 0);
  right.backgroundColor = th.card;
  right.cornerRadius = 14;
  right.setPadding(8, 10, 8, 8);
  if (v.listTitle) addList(right, v, th, 7);
  else addLine(right, v.kind === "empty" ? "Заполни расписание в приложении Scriptable" : "Уроков пока нет", Font.semiboldSystemFont(12), th.fg, 4);
  right.addSpacer();
}

function renderLarge(w, v, st, th) {
  w.setPadding(16, 16, 14, 16);
  const top = hstack(w);
  addLabel(top, `${DAYS[weekday(st.now)]}, ${dayMonth(st.now)}`, Font.semiboldSystemFont(13), th.fg2, 1, 0.8);
  top.addSpacer();
  if (v.remaining) addLabel(top, v.remaining, Font.boldSystemFont(13), th.fg, 1, 0.8);
  w.addSpacer(10);

  // Карточка «что сейчас»
  const card = hstack(w);
  card.backgroundColor = th.card;
  card.cornerRadius = 16;
  card.setPadding(12, 14, 12, 14);
  const info = vstack(card);
  addHeader(info, v, th, 11);
  info.addSpacer(3);
  addLine(info, v.title, Font.boldRoundedSystemFont(24), th.fg, 1, 0.55);
  const sub = joinDot(v.room, v.when);
  if (sub) addLine(info, sub, Font.mediumSystemFont(12), th.fg2, 1, 0.7);
  info.addSpacer(6);
  addInfo(info, v, th, 12);
  if (v.timer) {
    card.addSpacer(8);
    const tbox = vstack(card);
    tbox.size = new Size(108, 0);
    const lr = hstack(tbox);
    lr.addSpacer();
    addLabel(lr, v.timer.label, Font.semiboldSystemFont(11), th.fg2, 1, 0.7);
    addTimer(tbox, v.timer.date, Font.boldRoundedSystemFont(30), th.fg, true);
  }
  w.addSpacer(12);

  // Список уроков
  const schoolDay = ["lesson", "break", "before"].includes(st.kind);
  const lessons = schoolDay ? st.today : v.list;
  const title = schoolDay ? "Уроки сегодня" : v.listTitle;
  if (title && lessons.length) {
    addLine(w, title.toUpperCase(), Font.boldSystemFont(10), th.fg2);
    w.addSpacer(4);
    addDayList(w, lessons, st, th, schoolDay ? 7 : 8, schoolDay);
  }
  w.addSpacer();
}

function renderAccessory(w, v, family) {
  const white = Color.white();
  const dim = new Color("#FFFFFF", 0.7);
  if (family === "accessoryInline") {
    addLabel(w, v.inline, Font.semiboldSystemFont(14), white);
    return;
  }
  if (family === "accessoryCircular") {
    w.addAccessoryWidgetBackground = true;
    w.setPadding(4, 4, 4, 4);
    w.addSpacer();
    const r1 = hstack(w);
    r1.addSpacer();
    addSymbol(r1, v.icon, 15, white);
    r1.addSpacer();
    w.addSpacer(2);
    const r2 = hstack(w);
    r2.addSpacer();
    addLabel(r2, v.circle, Font.boldRoundedSystemFont(15), white, 1, 0.6);
    r2.addSpacer();
    w.addSpacer();
    return;
  }
  // accessoryRectangular
  w.setPadding(2, 2, 2, 2);
  const r1 = hstack(w);
  addSymbol(r1, v.icon, 12, white);
  r1.addSpacer(4);
  addLabel(r1, joinDot(v.title, v.room), Font.boldSystemFont(15), white, 1, 0.65);
  r1.addSpacer();
  if (v.timer) {
    const r2 = hstack(w);
    addLabel(r2, v.timer.label, Font.mediumSystemFont(13), white, 1, 0.8);
    r2.addSpacer(4);
    const t = r2.addDate(v.timer.date);
    t.applyTimerStyle();
    t.font = Font.boldRoundedSystemFont(13);
    t.textColor = white;
    t.lineLimit = 1;
    t.leftAlignText();
  } else if (v.when) {
    addLine(w, v.when, Font.mediumSystemFont(13), white, 1, 0.7);
  }
  addLine(w, v.rect3 || v.info, Font.mediumSystemFont(12), dim, 1, 0.7);
}

function buildWidget(data, now, family, param) {
  const st = computeState(data, now);
  const v = buildView(st, data);
  const w = new ListWidget();
  w.refreshAfterDate = nextRefresh(st);

  if (String(family).startsWith("accessory")) {
    renderAccessory(w, v, family);
    return w;
  }
  const th = makeTheme(data, st.kind, param);
  if (th.gradient) w.backgroundGradient = th.gradient;
  else w.backgroundColor = th.bg;

  if (family === "small") renderSmall(w, v, th);
  else if (family === "large" || family === "extraLarge") renderLarge(w, v, st, th);
  else renderMedium(w, v, th);
  return w;
}

function errorWidget(e) {
  const w = new ListWidget();
  w.backgroundColor = new Color("#1C1C1E");
  addLine(w, "Ошибка в расписании", Font.boldSystemFont(13), new Color("#FF6B6B"));
  w.addSpacer(4);
  addLine(w, String((e && e.message) || e), Font.systemFont(11), Color.white(), 6);
  w.addSpacer();
  return w;
}

// ─────────────────────────── Редактор (внутри приложения) ───────────────────────────

let DATA = loadData();
const ui = { table: null, screen: "main", day: 0 };

function save() {
  DATA.sample = false;
  saveData(DATA);
}

async function notify(title, message) {
  const a = new Alert();
  a.title = title;
  if (message) a.message = message;
  a.addAction("OK");
  await a.presentAlert();
}

async function confirm(title, message, okTitle, destructive = true) {
  const a = new Alert();
  a.title = title;
  if (message) a.message = message;
  if (destructive) a.addDestructiveAction(okTitle);
  else a.addAction(okTitle);
  a.addCancelAction("Отмена");
  return (await a.presentAlert()) === 0;
}

// Меню выбора: options = [{ title, destructive?, run }]
async function choose(title, message, options) {
  const a = new Alert();
  a.title = title;
  if (message) a.message = message;
  options.forEach((o) => (o.destructive ? a.addDestructiveAction(o.title) : a.addAction(o.title)));
  a.addCancelAction("Отмена");
  const i = await a.presentSheet();
  if (i >= 0 && options[i]) await options[i].run();
}

// Обёртка: запускает асинхронное действие и показывает ошибку, если она случилась.
function act(fn) {
  return () => {
    Promise.resolve()
      .then(fn)
      .then(render)
      .catch((e) => notify("Что-то пошло не так", String((e && e.message) || e)));
  };
}

function row(table, title, subtitle, onTap, opts = {}) {
  const r = new UITableRow();
  r.height = opts.height || (subtitle ? 62 : 48);
  if (opts.isHeader) r.isHeader = true;
  if (opts.bg) r.backgroundColor = opts.bg;
  const c = subtitle ? r.addText(title, subtitle) : r.addText(title);
  c.titleFont = opts.font || Font.semiboldSystemFont(16);
  if (opts.color) c.titleColor = opts.color;
  if (subtitle) {
    c.subtitleFont = Font.systemFont(13);
    c.subtitleColor = Color.gray();
  }
  if (onTap) {
    r.dismissOnSelect = false;
    r.onSelect = act(onTap);
  }
  table.addRow(r);
  return r;
}

function section(table, title) {
  const r = new UITableRow();
  r.height = 44;
  r.isHeader = true;
  const c = r.addText(title.toUpperCase());
  c.titleFont = Font.semiboldSystemFont(13);
  c.titleColor = Color.gray();
  table.addRow(r);
}

function render() {
  const t = ui.table;
  if (!t) return;
  t.removeAllRows();
  if (ui.screen === "day") fillDay(t, ui.day);
  else if (ui.screen === "bells") fillBells(t);
  else fillMain(t);
  t.reload();
}

function go(screen, day) {
  ui.screen = screen;
  if (day != null) ui.day = day;
}

function backRow(t) {
  row(t, "‹ Назад", null, () => go("main"), { color: Color.blue(), height: 44 });
}

function daySummary(d) {
  const subjects = DATA.days[d].filter(Boolean).map((s) => s.subject);
  if (!subjects.length) return "выходной";
  return `${lessonsWord(subjects.length)}: ${subjects.join(", ")}`;
}

// ── Главный экран ──
function fillMain(t) {
  const now = new Date();
  const st = computeState(DATA, now);
  const v = buildView(st, DATA);

  row(t, "📚 Расписание уроков", null, null, { font: Font.boldSystemFont(24), height: 64, isHeader: true });
  row(t, `${v.label || "Сейчас"}: ${v.title}`, joinDot(v.room, v.info || v.when), null, { font: Font.semiboldSystemFont(15) });
  if (DATA.sample) {
    row(t, "👋 Уроки и звонки уже вписаны", "Если что-то поменяется, нажми на день недели или на «🔔 Звонки».", null, {
      bg: Color.dynamic(new Color("#FFF4CC"), new Color("#3A3000")),
      height: 80,
    });
  }

  section(t, "Дни недели");
  for (let d = 0; d < SCHOOL_DAYS; d++) {
    const today = d === weekday(now) ? "  •  сегодня" : "";
    row(t, `${DAYS[d]}${today}`, daySummary(d), () => go("day", d));
  }

  section(t, "Настройки");
  const b = DATA.bells;
  row(t, "🔔 Звонки (время уроков)", b.length ? `${lessonsWord(b.length)} · ${b[0].start}–${b[b.length - 1].end}` : "не заданы", () => go("bells"));
  const vac = DATA.vacation;
  row(t, "🏖 Каникулы", vac ? `с ${dmy(parseDay(vac.from))} по ${dmy(parseDay(vac.to))}` : "не указаны", editVacation);
  row(t, "🎨 Цвет виджета", DATA.theme === "system" ? "Системный (светлый / тёмный)" : "Цветной (меняется: урок, перемена…)", pickTheme);

  section(t, "Посмотреть виджет");
  row(t, "👀 Маленький", null, () => preview("small"));
  row(t, "👀 Средний", null, () => preview("medium"));
  row(t, "👀 Большой", null, () => preview("large"));
  row(t, "👀 Экран блокировки", null, () => preview("accessoryRectangular"));

  section(t, "Поделиться");
  row(t, "📤 Скопировать расписание", "Отправь однокласснику — ему не придётся заполнять заново", exportData);
  row(t, "📥 Вставить расписание", "Из буфера обмена (то, что прислал одноклассник)", importData);

  section(t, "Ещё");
  row(t, "❓ Как добавить виджет на экран", null, howTo);
  row(t, "🗑 Удалить все уроки", null, clearAll, { color: Color.red() });
}

// ── Экран дня ──
function fillDay(t, d) {
  backRow(t);
  row(t, DAYS[d], "Нажми на урок, чтобы выбрать предмет", null, { font: Font.boldSystemFont(24), height: 70, isHeader: true });
  if (!DATA.bells.length) {
    row(t, "Сначала добавь звонки", "Вернись назад → «Звонки»", null);
    return;
  }
  DATA.bells.forEach((b, i) => {
    const slot = DATA.days[d][i];
    const r = new UITableRow();
    r.height = 58;
    r.dismissOnSelect = false;
    const num = r.addText(`${i + 1}`);
    num.widthWeight = 10;
    num.titleFont = Font.boldRoundedSystemFont(20);
    num.titleColor = slot ? Color.blue() : Color.gray();
    const time = r.addText(b.start, b.end);
    time.widthWeight = 22;
    time.titleFont = Font.mediumMonospacedSystemFont(14);
    time.subtitleFont = Font.mediumMonospacedSystemFont(12);
    time.subtitleColor = Color.gray();
    const subj = slot && slot.room ? r.addText(slot.subject, roomText(slot.room)) : r.addText(slot ? slot.subject : "— нет урока —");
    subj.widthWeight = 68;
    subj.titleFont = slot ? Font.semiboldSystemFont(16) : Font.systemFont(15);
    subj.titleColor = slot ? Color.dynamic(Color.black(), Color.white()) : Color.gray();
    if (slot && slot.room) {
      subj.subtitleFont = Font.systemFont(13);
      subj.subtitleColor = Color.gray();
    }
    r.onSelect = act(() => editSlot(d, i));
    t.addRow(r);
  });
  section(t, "Действия");
  row(t, "📋 Скопировать из другого дня", null, () => copyDay(d));
  row(t, "🧹 Очистить день", null, () => clearDay(d), { color: Color.red() });
}

function knownSubjects() {
  const seen = new Map();
  DATA.days.forEach((slots) =>
    slots.forEach((s) => {
      if (!s) return;
      const key = `${s.subject.toLowerCase()}|${s.room.toLowerCase()}`;
      if (!seen.has(key)) seen.set(key, s);
    })
  );
  return [...seen.values()].sort((a, b) => a.subject.localeCompare(b.subject, "ru") || a.room.localeCompare(b.room, "ru"));
}

function setSlot(d, i, slot) {
  DATA.days[d][i] = slot ? { subject: slot.subject, room: slot.room || "" } : null;
  save();
}

async function editSlot(d, i) {
  const b = DATA.bells[i];
  const slot = DATA.days[d][i];
  const now = slot ? `\nСейчас: ${joinDot(slot.subject, roomText(slot.room))}` : "";
  const options = [{ title: "✏️ Вписать новый предмет", run: () => manualSlot(d, i) }];
  knownSubjects().forEach((k) => options.push({ title: joinDot(k.subject, roomText(k.room)), run: () => setSlot(d, i, k) }));
  if (slot) {
    options.splice(1, 0, { title: "🚪 Поменять кабинет", run: () => manualSlot(d, i) });
    options.push({ title: "Убрать урок", destructive: true, run: () => setSlot(d, i, null) });
  }
  await choose(`${DAYS[d]}, ${i + 1}-й урок`, `${b.start}–${b.end}${now}`, options);
}

async function manualSlot(d, i) {
  const slot = DATA.days[d][i];
  const a = new Alert();
  a.title = `${DAYS[d]}, ${i + 1}-й урок`;
  a.message = "Кабинет можно не писать";
  a.addTextField("Предмет, например: Математика", slot ? slot.subject : "");
  a.addTextField("Кабинет, например: 214", slot ? slot.room : "");
  a.addAction("Сохранить");
  a.addCancelAction("Отмена");
  if ((await a.presentAlert()) !== 0) return;
  const subject = a.textFieldValue(0).trim();
  const room = a.textFieldValue(1).trim();
  setSlot(d, i, subject ? { subject, room } : null);
}

async function copyDay(d) {
  const options = [];
  for (let s = 0; s < SCHOOL_DAYS; s++) {
    if (s === d || !DATA.days[s].some(Boolean)) continue;
    options.push({
      title: `${DAYS[s]} (${lessonsWord(DATA.days[s].filter(Boolean).length)})`,
      run: () => {
        DATA.days[d] = DATA.days[s].map((x) => (x ? { ...x } : null));
        save();
      },
    });
  }
  if (!options.length) return notify("Нечего копировать", "В других днях пока нет уроков.");
  await choose(`Скопировать в: ${DAYS[d]}`, "Уроки этого дня заменятся", options);
}

async function clearDay(d) {
  if (await confirm(`Очистить ${DAYS[d].toLowerCase()}?`, "Все уроки этого дня будут удалены", "Очистить")) {
    DATA.days[d] = DATA.bells.map(() => null);
    save();
  }
}

// ── Экран звонков ──
function fillBells(t) {
  backRow(t);
  row(t, "🔔 Звонки", "Время одинаковое для всех дней. Нажми на урок, чтобы поменять.", null, { font: Font.boldSystemFont(24), height: 76, isHeader: true });
  const b = DATA.bells;
  b.forEach((bell, i) => {
    const len = parseTime(bell.end) - parseTime(bell.start);
    const gap = b[i + 1] ? parseTime(b[i + 1].start) - parseTime(bell.end) : null;
    row(t, `${i + 1} урок:  ${bell.start} – ${bell.end}`, `${len} мин${gap != null ? ` · потом перемена ${gap} мин` : ""}`, () => editBell(i));
  });
  section(t, "Действия");
  row(t, "➕ Добавить урок", null, addBell);
  row(t, "⚡ Заполнить автоматически", "Начало, длина урока и перемены", autoBells);
}

async function askTimes(title, start, end, withDelete) {
  const a = new Alert();
  a.title = title;
  a.message = "Время в формате 8:30";
  const f1 = a.addTextField("Начало", start);
  const f2 = a.addTextField("Конец", end);
  [f1, f2].forEach((f) => f && f.setNumbersAndPunctuationKeyboard && f.setNumbersAndPunctuationKeyboard());
  a.addAction("Сохранить");
  if (withDelete) a.addDestructiveAction("Удалить урок");
  a.addCancelAction("Отмена");
  const r = await a.presentAlert();
  if (r === 1 && withDelete) return { remove: true };
  if (r !== 0) return null;
  const s = parseTime(a.textFieldValue(0));
  const e = parseTime(a.textFieldValue(1));
  if (s == null || e == null) {
    await notify("Не понял время", "Напиши, например, 8:30 и 9:15");
    return null;
  }
  if (e <= s) {
    await notify("Урок заканчивается раньше, чем начинается", "Проверь время");
    return null;
  }
  return { start: fmtMin(s), end: fmtMin(e) };
}

async function editBell(i) {
  const b = DATA.bells[i];
  const res = await askTimes(`${i + 1}-й урок`, b.start, b.end, true);
  if (!res) return;
  if (res.remove) {
    const used = DATA.days.map((s, d) => (s[i] ? DAYS_SHORT[d] : null)).filter(Boolean);
    if (used.length && !(await confirm(`Удалить ${i + 1}-й урок?`, `На этом уроке стоят предметы (${used.join(", ")}). Они тоже удалятся.`, "Удалить"))) return;
    DATA.bells.splice(i, 1);
    DATA.days.forEach((s) => s.splice(i, 1));
  } else {
    DATA.bells[i] = res;
    sortBells(DATA);
  }
  save();
}

async function addBell() {
  const last = DATA.bells[DATA.bells.length - 1];
  const s = last ? Math.min(parseTime(last.end) + 10, 23 * 60) : 8 * 60 + 30;
  const res = await askTimes("Новый урок", fmtMin(s), fmtMin(Math.min(s + 45, 23 * 60 + 59)), false);
  if (!res) return;
  DATA.bells.push(res);
  DATA.days.forEach((slots) => slots.push(null));
  sortBells(DATA);
  save();
}

async function autoBells() {
  const b = DATA.bells;
  const len = b.length ? parseTime(b[0].end) - parseTime(b[0].start) : 45;
  const gaps = b.slice(1).map((x, i) => parseTime(x.start) - parseTime(b[i].end));
  const a = new Alert();
  a.title = "⚡ Звонки автоматически";
  a.message = "Перемены — через запятую, по порядку. Например: 10, 20, 20, 10, 10, 10";
  a.addTextField("Начало первого урока", b.length ? b[0].start : "08:30");
  a.addTextField("Длина урока, минут", String(len));
  a.addTextField("Перемены, минут", (gaps.length ? gaps : [10, 20, 20, 10, 10, 10]).join(", "));
  a.addTextField("Сколько уроков", String(b.length || 7));
  a.addAction("Заполнить");
  a.addCancelAction("Отмена");
  if ((await a.presentAlert()) !== 0) return;

  const start = parseTime(a.textFieldValue(0));
  const lessonLen = parseInt(a.textFieldValue(1), 10);
  const breakList = a.textFieldValue(2).split(/[^\d]+/).filter(Boolean).map(Number);
  const count = parseInt(a.textFieldValue(3), 10);
  if (start == null || !(lessonLen > 0) || !(count > 0) || count > 12) {
    return notify("Что-то не так с цифрами", "Проверь начало (8:30), длину урока и количество уроков (до 12)");
  }
  const bells = [];
  let t = start;
  for (let i = 0; i < count; i++) {
    if (t + lessonLen > 24 * 60 - 1) break;
    bells.push({ start: fmtMin(t), end: fmtMin(t + lessonLen) });
    t += lessonLen + (breakList[i] != null ? breakList[i] : breakList[breakList.length - 1] || 10);
  }
  const lost = DATA.days.some((s) => s.slice(bells.length).some(Boolean));
  if (lost && !(await confirm("Уроков станет меньше", "Предметы на последних уроках удалятся. Продолжить?", "Да"))) return;
  DATA.bells = bells;
  DATA.days = DATA.days.map((s) => bells.map((_, i) => s[i] || null));
  save();
}

// ── Каникулы, тема, превью ──
async function editVacation() {
  const v = DATA.vacation;
  const options = [{ title: v ? "Изменить даты" : "Указать даты каникул", run: askVacation }];
  if (v) options.push({ title: "Убрать каникулы", destructive: true, run: () => { DATA.vacation = null; save(); } });
  await choose("🏖 Каникулы", v ? `Сейчас: с ${dmy(parseDay(v.from))} по ${dmy(parseDay(v.to))}` : "В каникулы виджет не показывает уроки, а считает дни до школы.", options);
}

async function askVacation() {
  const now = new Date();
  const v = DATA.vacation;
  const a = new Alert();
  a.title = "Даты каникул";
  a.message = "Например: 29.12.2026 и 11.01.2027 (последний день включительно)";
  a.addTextField("Первый день", v ? dmy(parseDay(v.from)) : dmy(now));
  a.addTextField("Последний день", v ? dmy(parseDay(v.to)) : dmy(addDays(now, 7)));
  a.addAction("Сохранить");
  a.addCancelAction("Отмена");
  if ((await a.presentAlert()) !== 0) return;
  const from = parseDay(a.textFieldValue(0), now.getFullYear());
  let to = from && parseDay(a.textFieldValue(1), from.getFullYear());
  if (from && to && to < from && !/\d{1,2}\D\d{1,2}\D\d{2,4}/.test(a.textFieldValue(1).trim())) {
    to = new Date(to.getFullYear() + 1, to.getMonth(), to.getDate()); // 29.12 → 11.01 следующего года
  }
  if (!from || !to || to < from) return notify("Не понял даты", "Напиши, например, 29.12.2026 и 11.01.2027");
  DATA.vacation = { from: isoDay(from), to: isoDay(to) };
  save();
}

async function pickTheme() {
  await choose("🎨 Цвет виджета", null, [
    { title: "Цветной — меняется: урок, перемена, вечер", run: () => { DATA.theme = "color"; save(); } },
    { title: "Системный — светлый днём, тёмный ночью", run: () => { DATA.theme = "system"; save(); } },
  ]);
}

async function preview(family) {
  const w = buildWidget(DATA, new Date(), family);
  if (family === "small") await w.presentSmall();
  else if (family === "large") await w.presentLarge();
  else if (family === "accessoryRectangular" && w.presentAccessoryRectangular) await w.presentAccessoryRectangular();
  else await w.presentMedium();
}

// ── Поделиться ──
async function exportData() {
  const out = { bells: DATA.bells, days: DATA.days };
  Pasteboard.copy(JSON.stringify(out));
  await notify("Скопировано! 📋", "Вставь это в чат однокласснику. Он откроет скрипт, нажмёт «Вставить расписание» — и всё готово.");
}

async function importData() {
  const text = Pasteboard.paste();
  let parsed = null;
  try {
    parsed = JSON.parse(String(text || "").trim());
  } catch (e) {
    parsed = null;
  }
  const clean = parsed && Array.isArray(parsed.bells) ? sanitize(parsed) : null;
  if (!clean || !clean.bells.length) {
    return notify("В буфере нет расписания", "Сначала скопируй текст расписания, который тебе прислали (он начинается с {\"bells\"…)");
  }
  const count = clean.days.reduce((n, s) => n + s.filter(Boolean).length, 0);
  if (!(await confirm("Заменить расписание?", `Найдено: ${lessonsWord(clean.bells.length)} в день, всего ${count} в неделю. Твоё текущее расписание заменится.`, "Заменить"))) return;
  DATA.bells = clean.bells;
  DATA.days = clean.days;
  save();
}

async function clearAll() {
  if (await confirm("Удалить все уроки?", "Звонки останутся, а все предметы во всех днях удалятся.", "Удалить")) {
    DATA.days = DATA.days.map(() => DATA.bells.map(() => null));
    save();
  }
}

async function howTo() {
  await notify(
    "Как добавить виджет",
    [
      "1. На главном экране подержи палец на пустом месте, пока иконки не начнут дрожать.",
      "2. Нажми «Изменить» → «Добавить виджет» (или «+» в углу).",
      "3. Найди Scriptable, выбери размер и нажми «Добавить виджет».",
      "4. Подержи палец на новом виджете → «Изменить виджет».",
      "5. Script → выбери этот скрипт.",
      "6. When Interacting → Run Script (тогда нажатие на виджет откроет это меню).",
      "",
      "Для экрана блокировки: подержи палец на экране блокировки → «Настроить» → добавь виджет Scriptable.",
    ].join("\n")
  );
}

async function runApp() {
  ui.table = new UITable();
  ui.table.showSeparators = true;
  render();
  await ui.table.present(false);
}

// ─────────────────────────── Запуск ───────────────────────────

if (config.runsInWidget || config.runsInAccessoryWidget) {
  let widget;
  try {
    widget = buildWidget(DATA, new Date(), config.widgetFamily || "medium", args.widgetParameter);
  } catch (e) {
    widget = errorWidget(e);
  }
  Script.setWidget(widget);
} else {
  await runApp();
}
Script.complete();
