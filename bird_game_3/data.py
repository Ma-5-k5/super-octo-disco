# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.10 — data.py
Чистые данные и формулы игры. Без импорта Ursina.

Содержимое:
  • версия, палитра интерфейса, цветовые утилиты
  • 6 классов + навыки класса (клавиша C)
  • стихии и статусы
  • 33 типа способностей, слоты ЛКМ/ПКМ/Q/E/R/F
  • 22 птицы: статы, цвета, форма модели, лор, способности, пассивки, скины, эволюции
  • звёзды, уровни, перья-предметы, мутаген, формулы прокачки
  • яйца, редкости, пити-счётчики, бросок яйца, дубликаты
  • 9 карт, категории «Обычный» / «Соревновательный» / «Тренировка»,
    8 под-режимов, звания, Премьер-рейтинг, Hyper Bird, события хаоса
  • 3 сложности, зона, волны, лётная физика
  • ломающиеся объекты, пикапы, награды за бой, подсказки
  • имена ботов, новости, советы загрузки, пресеты и тонкие настройки графики
"""

import random

# ═══════════════════════════════════════════════════════════════════════════
#  ВЕРСИЯ
# ═══════════════════════════════════════════════════════════════════════════

GAME_TITLE = "BIRD GAME 3"
VERSION = "3.10"
VERSION_FULL = "v3.10"
BUILD_ID = "310-0b1d"
SAVE_VERSION = 5  # версия схемы save.json (миграции — в save.py)

# ═══════════════════════════════════════════════════════════════════════════
#  ПАЛИТРА ИНТЕРФЕЙСА
# ═══════════════════════════════════════════════════════════════════════════

UI = {
    "bg": "#070912",
    "bg2": "#0c1020",
    "panel": "#0f1528",
    "panel_alpha": 0.82,
    "panel_hi": "#16203a",
    "border": "#2a4a7a",
    "border_hi": "#4cc9f0",
    "text": "#e6edf7",
    "text_dim": "#8b97b0",
    "text_mute": "#56617a",
    "cyan": "#22d3ee",
    "amber": "#fbbf24",
    "magenta": "#f43f5e",
    "green": "#4ade80",
    "violet": "#b07aff",
    "red": "#ef4444",
    "orange": "#fb923c",
    "white": "#ffffff",
    "black": "#000000",
    "hp": "#4ade80",
    "hp_low": "#f43f5e",
    "hp_mid": "#fbbf24",
    "stamina": "#22d3ee",
    "shield": "#93c5fd",
    "xp": "#b07aff",
    "zone": "#ff2a3d",
    "zone_edge": "#ff8a3d",
    "ally": "#22d3ee",
    "enemy": "#f43f5e",
    "unique_grad": ("#7c3aed", "#d946ef"),  # градиент тега «УНИКАЛЬНАЯ»
    "evo_tag": "#4ade80",
}

CURRENCY_ICON = "🪶"
CURRENCY_NAME = "перья"
SP_ICON = "✨"
SP_NAME = "SP"
XP_NAME = "опыт"


# ═══════════════════════════════════════════════════════════════════════════
#  ЦВЕТОВЫЕ И ТЕКСТОВЫЕ УТИЛИТЫ (чистый Python)
# ═══════════════════════════════════════════════════════════════════════════

def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def hex_to_rgb(h):
    """'#rrggbb' / '#rgb' -> (r, g, b) в диапазоне 0..1."""
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def hex_to_rgba(h, a=1.0):
    r, g, b = hex_to_rgb(h)
    return (r, g, b, a)


def rgb_to_hex(r, g, b):
    return "#{:02x}{:02x}{:02x}".format(
        int(clamp(r, 0, 1) * 255 + 0.5),
        int(clamp(g, 0, 1) * 255 + 0.5),
        int(clamp(b, 0, 1) * 255 + 0.5),
    )


def mix_hex(a, b, t):
    """Смешать два hex-цвета, t=0 -> a, t=1 -> b."""
    ra, ga, ba = hex_to_rgb(a)
    rb, gb, bb = hex_to_rgb(b)
    return rgb_to_hex(lerp(ra, rb, t), lerp(ga, gb, t), lerp(ba, bb, t))


def shade(h, k):
    """k > 0 — осветлить к белому, k < 0 — затемнить к чёрному (|k| 0..1)."""
    if k >= 0:
        return mix_hex(h, "#ffffff", k)
    return mix_hex(h, "#000000", -k)


def fmt_int(n):
    """12345 -> '12 345'."""
    n = int(round(n))
    s = f"{abs(n):,}".replace(",", " ")
    return "-" + s if n < 0 else s


def plural_ru(n, one, few, many):
    """plural_ru(5, 'перо', 'пера', 'перьев') -> 'перьев'."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def star_string(stars, total=6, full="★", empty="☆"):
    return full * stars + empty * (total - stars)


def fmt_time(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


# ═══════════════════════════════════════════════════════════════════════════
#  КЛАССЫ (6) И НАВЫКИ КЛАССА (клавиша C)
# ═══════════════════════════════════════════════════════════════════════════

CLASS_ORDER = ["killer", "tank", "healer", "fighter", "marksman", "mage"]

CLASSES = {
    "killer": {
        "name": "Убийца", "icon": "🗡️", "abbr": "УБ", "color": "#f43f5e",
        "hp": 0.90, "dmg": 1.12, "spd": 1.18,
        "desc": "Быстрый и хрупкий. Врывается, режет, исчезает.",
        "skill": {
            "id": "shadow_dash", "name": "Рывок-тень", "icon": "🌑",
            "desc": "Телепорт на 6 м по взгляду и удар по всем вокруг точки появления.",
            "cd": 9.0, "dist": 6.0, "radius": 3.5, "mult": 1.0, "hold": False,
        },
    },
    "tank": {
        "name": "Танк", "icon": "🛡️", "abbr": "ТН", "color": "#38bdf8",
        "hp": 1.35, "dmg": 0.95, "spd": 0.85,
        "desc": "Живучий и медленный. Держит удар, пока остальные работают.",
        "skill": {
            "id": "block", "name": "Блок", "icon": "🛡️",
            "desc": "Держите C: −65% входящего урона, но −60% скорости.",
            "cd": 0.0, "reduce": 0.65, "slow": 0.60, "hold": True,
        },
    },
    "healer": {
        "name": "Лекарь", "icon": "💚", "abbr": "ЛК", "color": "#4ade80",
        "hp": 1.00, "dmg": 0.90, "spd": 1.05,
        "desc": "Держит команду на ногах. Сам тоже не дурак подлечиться.",
        "skill": {
            "id": "heal", "name": "Хиль", "icon": "✚",
            "desc": "Лечит себя и союзников в радиусе 9 м на 22% здоровья.",
            "cd": 8.0, "radius": 9.0, "heal_pct": 0.22, "hold": False,
        },
    },
    "fighter": {
        "name": "Боец", "icon": "👊", "abbr": "БЦ", "color": "#fbbf24",
        "hp": 1.05, "dmg": 1.12, "spd": 1.00,
        "desc": "Крепкий середнячок. Лезет в драку и выходит из неё первым.",
        "skill": {
            "id": "rage", "name": "Ярость", "icon": "💢",
            "desc": "+35% урона на 3 секунды.",
            "cd": 9.0, "dur": 3.0, "dmg_bonus": 0.35, "hold": False,
        },
    },
    "marksman": {
        "name": "Стрелок", "icon": "🏹", "abbr": "СТ", "color": "#a78bfa",
        "hp": 0.95, "dmg": 1.05, "spd": 1.05,
        "desc": "Работает с дистанции. Чем дальше враг — тем ему обиднее.",
        "skill": {
            "id": "focus", "name": "Фокус", "icon": "🎯",
            "desc": "3 секунды усиленных выстрелов: +40% урона снарядов, +40% их скорости.",
            "cd": 9.0, "dur": 3.0, "dmg_bonus": 0.40, "proj_speed": 1.40, "hold": False,
        },
    },
    "mage": {
        "name": "Маг", "icon": "🔮", "abbr": "МГ", "color": "#b07aff",
        "hp": 1.00, "dmg": 1.05, "spd": 1.00,
        "desc": "Ровно посередине по статам. Сила — в магических способностях.",
        "skill": {
            "id": "arcane_shift", "name": "Аркан-сдвиг", "icon": "✦",
            "desc": "Телепорт на 7 м. Врагов в 5 м от точки появления метит: +25% урона по ним 1.5 с.",
            "cd": 7.0, "dist": 7.0, "mark_radius": 5.0, "mark_bonus": 0.25,
            "mark_dur": 1.5, "hold": False,
        },
    },
}


# ═══════════════════════════════════════════════════════════════════════════
#  СТИХИИ И СТАТУСЫ
# ═══════════════════════════════════════════════════════════════════════════

ELEMENT_REF_DMG = 12.0  # урон источника, при котором стихия даёт базовый DPS

ELEMENTS = {
    "burn": {
        "name": "Горение", "icon": "🔥", "color": "#ff7a1a",
        "dps": 4.0, "dur": 4.0,
        "desc": "4 урона/с в течение 4 с.",
    },
    "poison": {
        "name": "Яд", "icon": "☠️", "color": "#84cc16",
        "dps": 2.5, "dur": 5.0, "cam_shake": 0.35, "lift_mul": 0.65,
        "desc": "2.5 урона/с в течение 5 с, трясёт камеру и снижает подъёмную силу.",
    },
    "frost": {
        "name": "Мороз", "icon": "❄️", "color": "#7dd3fc",
        "dps": 1.5, "dur": 4.0, "slow": 0.40,
        "desc": "1.5 урона/с в течение 4 с и −40% скорости.",
    },
}


def element_dps(element, src_dmg):
    """DPS стихии растёт от урона источника."""
    e = ELEMENTS[element]
    return e["dps"] * max(0.5, src_dmg / ELEMENT_REF_DMG)


# Чипы статусов для HUD. kind: debuff / buff
STATUSES = {
    "burn":   {"name": "Горение", "icon": "🔥", "abbr": "ГОР", "color": "#ff7a1a", "kind": "debuff"},
    "poison": {"name": "Яд", "icon": "☠️", "abbr": "ЯД", "color": "#84cc16", "kind": "debuff"},
    "frost":  {"name": "Мороз", "icon": "❄️", "abbr": "МРЗ", "color": "#7dd3fc", "kind": "debuff"},
    "slow":   {"name": "Замедление", "icon": "🐌", "abbr": "ЗМД", "color": "#94a3b8", "kind": "debuff"},
    "daze":   {"name": "Сбит прицел", "icon": "💫", "abbr": "ОГЛ", "color": "#facc15", "kind": "debuff"},
    "mark":   {"name": "Метка", "icon": "✦", "abbr": "МТК", "color": "#b07aff", "kind": "debuff"},
    "rage":   {"name": "Ярость", "icon": "💢", "abbr": "ЯРС", "color": "#f97316", "kind": "buff"},
    "focus":  {"name": "Фокус", "icon": "🎯", "abbr": "ФКС", "color": "#a78bfa", "kind": "buff"},
    "ward":   {"name": "Барьер", "icon": "🔰", "abbr": "БАР", "color": "#60a5fa", "kind": "buff"},
    "shield": {"name": "Щит", "icon": "🛡️", "abbr": "ЩИТ", "color": "#93c5fd", "kind": "buff"},
    "block":  {"name": "Блок", "icon": "🧱", "abbr": "БЛК", "color": "#38bdf8", "kind": "buff"},
    "iframe": {"name": "Неуязвимость", "icon": "✧", "abbr": "НЕУ", "color": "#ffffff", "kind": "buff"},
    "regen":  {"name": "Регенерация", "icon": "✚", "abbr": "РЕГ", "color": "#4ade80", "kind": "buff"},
    "sprint": {"name": "Спринт", "icon": "»", "abbr": "СПР", "color": "#22d3ee", "kind": "buff"},
}

RAGE_DMG_BONUS = 0.35      # ярость (боец, клич, гипер-ярость)
MARK_DMG_BONUS = 0.25      # метка мага
WARD_REDUCE = 0.50         # барьер
DAZE_AIM_JITTER = 14.0     # градусов разброса прицела при «сбитом прицеле»
WOUNDED_THRESHOLD = 0.5    # «раненый» — меньше 50% HP


# ═══════════════════════════════════════════════════════════════════════════
#  СЛОТЫ СПОСОБНОСТЕЙ
# ═══════════════════════════════════════════════════════════════════════════

SLOT_KEYS = ["pk", "ds", "at", "sp", "ul", "hy"]

SLOTS = [
    {"key": "pk", "label": "ЛКМ", "input": "left mouse down",  "star": 1, "name": "Основная"},
    {"key": "ds", "label": "ПКМ", "input": "right mouse down", "star": 2, "name": "Рывок"},
    {"key": "at", "label": "Q",   "input": "q",                "star": 3, "name": "Атака"},
    {"key": "sp", "label": "E",   "input": "e",                "star": 4, "name": "Особая"},
    {"key": "ul", "label": "R",   "input": "r",                "star": 5, "name": "Ульта"},
    {"key": "hy", "label": "F",   "input": "f",                "star": 6, "name": "Гипер"},
]

CLASS_SKILL_KEY = "c"


def slot_unlocked(slot_index, stars):
    return stars >= SLOTS[slot_index]["star"]


# ═══════════════════════════════════════════════════════════════════════════
#  ТИПЫ СПОСОБНОСТЕЙ (33)
#  kind — как реализуется в abilities.py:
#    melee      удар перед собой (range, arc)
#    dash       рывок по взгляду (dist, dur, iframes, ram_radius)
#    lunge      выпад со стихией птицы
#    cone       конус перед собой (range, arc)
#    combo      серия ударов (hits, interval)
#    projectile снаряды (count, spread, speed, homing, pierce)
#    radial     круговой залп снарядов
#    teleport   телепорт + круговой урон
#    leap       прыжок-удар в точку прицела
#    dive       пике-таран
#    aoe        волна вокруг себя
#    chain      цепная молния
#    heal       лечение (heal_pct, radius или team)
#    buff       баф на себя
#    meteor     метеор(ы) в точку прицела
#    beam       пронзающий луч
#  mult — множитель урона от стата урона птицы.
#  У лечащих mult — урон импульса по врагам в pulse_radius.
# ═══════════════════════════════════════════════════════════════════════════

ABILITIES = {
    # ── базовые ────────────────────────────────────────────────────────────
    "peck": {
        "name": "Клевок", "icon": "🪶", "abbr": "КЛВ", "color": "#e6edf7",
        "kind": "melee", "cd": 0.45, "mult": 1.0,
        "range": 2.6, "arc": 75.0, "breaks": True, "is_peck": True,
        "desc": "Удар клювом перед собой. Ломает ящики, бочки и телевизоры.",
        "sfx": "peck",
    },
    "dash": {
        "name": "Рывок", "icon": "💨", "abbr": "РЫВ", "color": "#22d3ee",
        "kind": "dash", "cd": 2.5, "mult": 0.8,
        "dist": 9.0, "dur": 0.24, "iframes": 0.28, "ram_radius": 1.8,
        "desc": "Рывок по направлению взгляда. Кадры неуязвимости и таран всех на пути.",
        "sfx": "dash",
    },
    "dotlunge": {
        "name": "Стихийный выпад", "icon": "🧪", "abbr": "ВЫП", "color": "#84cc16",
        "kind": "lunge", "cd": 6.0, "mult": 0.9,
        "dist": 6.0, "dur": 0.2, "radius": 2.4, "element": "bird", "element_required": True,
        "desc": "Выпад вперёд с наложением стихии птицы.",
        "sfx": "dash",
    },
    "shove": {
        "name": "Толчок", "icon": "🤜", "abbr": "ТЛК", "color": "#fbbf24",
        "kind": "cone", "cd": 6.0, "mult": 0.7,
        "range": 4.0, "arc": 90.0, "knock": 16.0, "daze": 1.0,
        "desc": "Толчок: отбрасывает на 16 и сбивает прицел.",
        "sfx": "hit",
    },
    "healp": {
        "name": "Подлечка", "icon": "💚", "abbr": "ЛЕЧ", "color": "#4ade80",
        "kind": "heal", "cd": 6.0, "mult": 0.6,
        "heal_pct": 0.20, "radius": 10.0, "pulse_radius": 3.5, "team": False,
        "desc": "Лечит себя и союзников в 10 м на 20% здоровья. Врагов рядом обжигает.",
        "sfx": "heal",
    },
    "flurry": {
        "name": "Шквал ударов", "icon": "👊", "abbr": "ШКВ", "color": "#fb923c",
        "kind": "combo", "cd": 6.0, "mult": 0.5,
        "hits": 3, "interval": 0.09, "range": 2.9, "arc": 80.0,
        "desc": "Серия из 3 ударов с интервалом 90 мс.",
        "sfx": "peck",
    },
    "snipe": {
        "name": "Снайперский болт", "icon": "🎯", "abbr": "СНП", "color": "#a78bfa",
        "kind": "projectile", "cd": 6.0, "mult": 1.8,
        "count": 1, "spread": 0.0, "speed": 40.0, "homing": 2.2, "life": 1.6,
        "radius": 0.45, "proj": "bolt",
        "desc": "Дальний болт 40 м/с с самонаведением.",
        "sfx": "shoot",
    },
    "shadowstep": {
        "name": "Шаг тени", "icon": "🌑", "abbr": "ТЕН", "color": "#7c3aed",
        "kind": "teleport", "cd": 10.0, "mult": 1.2,
        "dist": 9.0, "radius": 4.5,
        "desc": "Телепорт на 9 м и круговой урон в радиусе 4.5 м.",
        "sfx": "dash",
    },
    "slam": {
        "name": "Сокрушение", "icon": "💥", "abbr": "СКР", "color": "#f59e0b",
        "kind": "leap", "cd": 10.0, "mult": 1.6,
        "range": 16.0, "radius": 6.5, "knock": 14.0, "leap_time": 0.45,
        "desc": "Прыжок-удар в точку прицела, радиус 6.5 м, отбрасывание.",
        "sfx": "nova",
    },
    "healnova": {
        "name": "Волна исцеления", "icon": "💞", "abbr": "ВЛН", "color": "#4ade80",
        "kind": "heal", "cd": 10.0, "mult": 0.9,
        "heal_pct": 0.25, "radius": 14.0, "pulse_radius": 7.0, "team": False,
        "desc": "Волна лечения на 25% в радиусе 14 м. Врагов в 7 м задевает.",
        "sfx": "heal",
    },
    "warcry": {
        "name": "Боевой клич", "icon": "📣", "abbr": "КЛЧ", "color": "#f97316",
        "kind": "aoe", "cd": 10.0, "mult": 1.4,
        "radius": 5.5, "rage": 2.0,
        "desc": "Клич: урон в радиусе 5.5 м и ярость на 2 с.",
        "sfx": "nova",
    },
    "burst3": {
        "name": "Тройной залп", "icon": "🔱", "abbr": "ЗЛП", "color": "#38bdf8",
        "kind": "projectile", "cd": 10.0, "mult": 0.9,
        "count": 3, "spread": 18.0, "speed": 34.0, "homing": 0.0, "life": 1.4,
        "radius": 0.45, "proj": "feather",
        "desc": "Веер из 3 снарядов.",
        "sfx": "shoot",
    },
    "gust": {
        "name": "Порыв ветра", "icon": "🌪️", "abbr": "ПРВ", "color": "#e0f2fe",
        "kind": "cone", "cd": 9.0, "mult": 1.0,
        "range": 9.0, "arc": 75.0, "knock": 18.0, "drain_stamina": True,
        "desc": "Порыв ветра: отбрасывает на 18 и обнуляет стамину.",
        "sfx": "flap",
    },
    "dive": {
        "name": "Пике", "icon": "🦅", "abbr": "ПКЕ", "color": "#f43f5e",
        "kind": "dive", "cd": 12.0, "mult": 2.4,
        "speed_mul": 4.2, "dur": 0.55, "radius": 3.2, "pitch": -35.0,
        "desc": "Пике-таран вниз-вперёд на скорости ×4.2.",
        "sfx": "dash",
    },
    "bolt": {
        "name": "Магический сгусток", "icon": "🔮", "abbr": "СГС", "color": "#b07aff",
        "kind": "projectile", "cd": 6.0, "mult": 1.6, "magic": True,
        "count": 1, "spread": 0.0, "speed": 26.0, "homing": 4.0, "life": 2.2,
        "radius": 0.7, "proj": "orb",
        "desc": "Магический самонаводящийся сгусток.",
        "sfx": "shoot",
    },
    "nova": {
        "name": "Нова", "icon": "✴️", "abbr": "НОВ", "color": "#c084fc",
        "kind": "aoe", "cd": 9.0, "mult": 1.3, "magic": True,
        "radius": 7.0, "slow": 0.8, "slow_amount": 0.5,
        "desc": "Волна силы 7 м: урон и замедление на 0.8 с.",
        "sfx": "nova",
    },
    "chain": {
        "name": "Цепная молния", "icon": "⚡", "abbr": "ЦПЬ", "color": "#a5b4fc",
        "kind": "chain", "cd": 10.0, "mult": 1.1, "magic": True,
        "targets": 3, "falloff": 0.20, "range": 16.0, "jump": 9.0,
        "desc": "Цепная молния до 3 целей, −20% урона за каждый отскок.",
        "sfx": "shoot",
    },
    "drain": {
        "name": "Иссушение", "icon": "🩸", "abbr": "ИСШ", "color": "#e11d48",
        "kind": "cone", "cd": 8.0, "mult": 1.0, "magic": True,
        "range": 8.0, "arc": 60.0, "lifesteal": 0.5,
        "desc": "Конус жизни: урон и лечение себе на 50% нанесённого.",
        "sfx": "heal",
    },
    "ward": {
        "name": "Барьер", "icon": "🔰", "abbr": "БАР", "color": "#60a5fa",
        "kind": "buff", "cd": 12.0, "mult": 0.0, "magic": True,
        "ward": 3.0,
        "desc": "Барьер: −50% входящего урона на 3 с.",
        "sfx": "ult",
    },
    # ── ульты ─────────────────────────────────────────────────────────────
    "execstorm": {
        "name": "Шторм казни", "icon": "🌀", "abbr": "ШТМ", "color": "#f43f5e",
        "kind": "radial", "cd": 18.0, "mult": 1.05,
        "count": 10, "speed": 30.0, "life": 1.2, "radius": 0.5, "element": "bird",
        "proj": "feather",
        "desc": "Круговой залп из 10 снарядов со стихией птицы (если она есть).",
        "sfx": "ult",
    },
    "fortress": {
        "name": "Крепость", "icon": "🏰", "abbr": "КРП", "color": "#38bdf8",
        "kind": "aoe", "cd": 18.0, "mult": 2.2,
        "radius": 9.0, "knock": 22.0, "shield_pct": 0.30, "shield_dur": 4.0,
        "desc": "Щит на 30% здоровья и отбрасывание на 22 в радиусе 9 м.",
        "sfx": "ult",
    },
    "teamheal": {
        "name": "Исцеление команды", "icon": "💖", "abbr": "ИСЦ", "color": "#4ade80",
        "kind": "heal", "cd": 18.0, "mult": 1.2,
        "heal_pct": 0.40, "radius": 0.0, "pulse_radius": 6.0, "team": True,
        "cleanse": True,
        "desc": "Исцеляет всю команду на 40% и снимает стихии.",
        "sfx": "heal",
    },
    "spin": {
        "name": "Вихрь перьев", "icon": "🌪️", "abbr": "ВХР", "color": "#fde68a",
        "kind": "aoe", "cd": 18.0, "mult": 2.2,
        "radius": 7.0, "ticks": 4, "tick_interval": 0.18,
        "desc": "Вихрь перьев 7 м: 4 удара по всем вокруг.",
        "sfx": "ult",
    },
    "arrowrain": {
        "name": "Шквал стрел", "icon": "🏹", "abbr": "ШКЛ", "color": "#a78bfa",
        "kind": "projectile", "cd": 18.0, "mult": 1.1,
        "count": 8, "spread": 50.0, "speed": 32.0, "homing": 0.6, "life": 1.5,
        "radius": 0.45, "proj": "feather",
        "desc": "Шквал из 8 снарядов веером.",
        "sfx": "ult",
    },
    "meteor": {
        "name": "Метеор", "icon": "☄️", "abbr": "МТР", "color": "#fb923c",
        "kind": "meteor", "cd": 18.0, "mult": 2.2, "magic": True,
        "count": 1, "spread": 0.0, "delay": 0.6, "radius": 7.0, "range": 40.0,
        "desc": "Метеор падает в точку прицела через 0.6 с, радиус 7 м.",
        "sfx": "ult",
    },
    # ── гипер ─────────────────────────────────────────────────────────────
    "hyperdot": {
        "name": "ГИПЕР: Стихийный взрыв", "icon": "☢️", "abbr": "ГСТ", "color": "#a3e635",
        "kind": "aoe", "cd": 30.0, "mult": 2.0, "hyper": True,
        "radius": 8.0, "element": "bird", "element_required": True, "extend": 3.0,
        "desc": "Стихийный взрыв 8 м и продление всех эффектов стихий на целях на 3 с.",
        "sfx": "hyper",
    },
    "hyperwall": {
        "name": "ГИПЕР: Сейсмический удар", "icon": "🌋", "abbr": "ГСЙ", "color": "#38bdf8",
        "kind": "aoe", "cd": 30.0, "mult": 3.0, "hyper": True,
        "radius": 12.0, "knock": 30.0,
        "desc": "Сейсмический удар радиусом 12 м, отбрасывание на 30.",
        "sfx": "hyper",
    },
    "hypeheal": {
        "name": "ГИПЕР: Полное исцеление", "icon": "👼", "abbr": "ГИС", "color": "#4ade80",
        "kind": "heal", "cd": 30.0, "mult": 1.5, "hyper": True,
        "heal_pct": 1.0, "radius": 0.0, "pulse_radius": 8.0, "team": True,
        "cleanse": True, "shield_pct": 0.25, "shield_dur": 4.0,
        "desc": "Полностью исцеляет команду и даёт щиты на 4 с.",
        "sfx": "hyper",
    },
    "hyperrage": {
        "name": "ГИПЕР: Неистовство", "icon": "😡", "abbr": "ГЯР", "color": "#f97316",
        "kind": "aoe", "cd": 30.0, "mult": 3.0, "hyper": True,
        "radius": 8.0, "rage": 5.0,
        "desc": "Взрыв 8 м и ярость на 5 с.",
        "sfx": "hyper",
    },
    "hypershot": {
        "name": "ГИПЕР: Пронзающий луч", "icon": "🔆", "abbr": "ГЛЧ", "color": "#fef08a",
        "kind": "beam", "cd": 30.0, "mult": 3.2, "hyper": True,
        "range": 45.0, "width": 1.6, "pierce": True, "charge": 0.25,
        "desc": "Пронзающий луч на 45 м — бьёт всех на линии.",
        "sfx": "hyper",
    },
    "hypernova": {
        "name": "ГИПЕР: Сверхнова", "icon": "🌟", "abbr": "ГНВ", "color": "#c084fc",
        "kind": "aoe", "cd": 30.0, "mult": 2.6, "hyper": True, "magic": True,
        "radius": 12.0, "slow": 2.0, "slow_amount": 0.5,
        "desc": "Волна силы 12 м и замедление на 2 с.",
        "sfx": "hyper",
    },
    "hyperchain": {
        "name": "ГИПЕР: Грозовая сеть", "icon": "🌩️", "abbr": "ГЦП", "color": "#a5b4fc",
        "kind": "chain", "cd": 30.0, "mult": 2.4, "hyper": True, "magic": True,
        "targets": 6, "falloff": 0.10, "range": 22.0, "jump": 22.0,
        "desc": "Цепная молния по 6 целям в радиусе 22 м.",
        "sfx": "hyper",
    },
    "hypermeteor": {
        "name": "ГИПЕР: Метеоритный дождь", "icon": "🌠", "abbr": "ГМТ", "color": "#fb923c",
        "kind": "meteor", "cd": 30.0, "mult": 3.4, "hyper": True, "magic": True,
        "count": 3, "spread": 9.0, "delay": 0.6, "radius": 8.0, "range": 45.0,
        "desc": "Три метеора веером, радиус каждого 8 м.",
        "sfx": "hyper",
    },
}

ABILITY_ORDER = [
    "peck", "dash", "dotlunge", "shove", "healp", "flurry", "snipe", "shadowstep",
    "slam", "healnova", "warcry", "burst3", "gust", "dive", "bolt", "nova", "chain",
    "drain", "ward", "execstorm", "fortress", "teamheal", "spin", "arrowrain",
    "meteor", "hyperdot", "hyperwall", "hypeheal", "hyperrage", "hypershot",
    "hypernova", "hyperchain", "hypermeteor",
]


def ability(ab_type):
    return ABILITIES[ab_type]


def is_hyper(ab_type):
    return bool(ABILITIES[ab_type].get("hyper"))


def is_magic(ab_type):
    return bool(ABILITIES[ab_type].get("magic"))


def ability_range(ab_type):
    """Ориентировочная дистанция применения — для ботов."""
    a = ABILITIES[ab_type]
    k = a["kind"]
    if k in ("melee", "combo"):
        return a["range"]
    if k == "cone":
        return a["range"] * 0.9
    if k in ("dash", "lunge"):
        return a["dist"] + 1.0
    if k == "teleport":
        return a["dist"] + a["radius"] * 0.5
    if k == "leap":
        return a["range"]
    if k == "dive":
        return 16.0
    if k == "aoe":
        return a["radius"] * 0.85
    if k == "radial":
        return 14.0
    if k == "projectile":
        return min(40.0, a["speed"] * a["life"] * 0.8)
    if k == "chain":
        return a["range"]
    if k == "meteor":
        return a["range"] * 0.8
    if k == "beam":
        return a["range"] * 0.9
    if k == "heal":
        return a["radius"] if a["radius"] else 999.0
    if k == "buff":
        return 12.0
    return 6.0


# ═══════════════════════════════════════════════════════════════════════════
#  РЕДКОСТЬ (wG) И ЗВЁЗДЫ
# ═══════════════════════════════════════════════════════════════════════════

RARITIES = {
    1: {"name": "Обычная", "color": "#9ca3af"},
    2: {"name": "Необычная", "color": "#4ade80"},
    3: {"name": "Редкая", "color": "#38bdf8"},
    4: {"name": "Эпическая", "color": "#b07aff"},
    5: {"name": "Легендарная", "color": "#fbbf24"},
    6: {"name": "Мифическая", "color": "#f43f5e"},
}

MAX_STARS = 6
MAX_LEVEL = 50

STARS = {
    1: {"name": "Бронза",  "color": "#cd7f32", "level_cap": 5},
    2: {"name": "Серебро", "color": "#c7d2de", "level_cap": 10},
    3: {"name": "Золото",  "color": "#fbbf24", "level_cap": 15},
    4: {"name": "Алмаз",   "color": "#67e8f9", "level_cap": 20},
    5: {"name": "Платина", "color": "#e2e8f0", "level_cap": 30},
    6: {"name": "Рубин",   "color": "#e0115f", "level_cap": 50},
}

# Требования для получения звезды N: уровень, свободный опыт SP, перо-предмет
STAR_REQUIREMENTS = {
    2: {"level": 5,  "sp": 150, "item": "feather_silver"},
    3: {"level": 10, "sp": 250, "item": "feather_gold"},
    4: {"level": 15, "sp": 350, "item": "feather_diamond"},
    5: {"level": 20, "sp": 450, "item": "feather_platinum"},
    6: {"level": 30, "sp": 600, "item": "feather_ruby"},
}

MAX_LEVEL_TEXT = "МАКСИМУМ УРОВНЕЙ"


def level_cap(stars):
    return STARS[clamp(int(stars), 1, MAX_STARS)]["level_cap"]


def level_cost(level):
    """Личный опыт птицы, нужный для перехода с level на level+1."""
    return 25 + level * 8


def total_xp_to_level(level):
    """Суммарный опыт с 1 уровня до level."""
    return sum(level_cost(l) for l in range(1, level))


# ═══════════════════════════════════════════════════════════════════════════
#  ПРЕДМЕТЫ МАГАЗИНА
# ═══════════════════════════════════════════════════════════════════════════

ITEMS = {
    "feather_silver": {
        "name": "Серебряное перо", "icon": "🪶", "price": 150, "kind": "feather",
        "star": 2, "color": "#c7d2de",
        "desc": "Нужно для получения ★2 (Серебро).",
    },
    "feather_gold": {
        "name": "Золотое перо", "icon": "🪶", "price": 400, "kind": "feather",
        "star": 3, "color": "#fbbf24",
        "desc": "Нужно для получения ★3 (Золото).",
    },
    "feather_diamond": {
        "name": "Алмазное перо", "icon": "💎", "price": 900, "kind": "feather",
        "star": 4, "color": "#67e8f9",
        "desc": "Нужно для получения ★4 (Алмаз).",
    },
    "feather_platinum": {
        "name": "Платиновое перо", "icon": "🪶", "price": 2000, "kind": "feather",
        "star": 5, "color": "#e2e8f0",
        "desc": "Нужно для получения ★5 (Платина).",
    },
    "feather_ruby": {
        "name": "Рубиновое перо", "icon": "♦️", "price": 4000, "kind": "feather",
        "star": 6, "color": "#e0115f",
        "desc": "Нужно для получения ★6 (Рубин).",
    },
    "mutagen": {
        "name": "Мутаген", "icon": "🧬", "price": 1000, "kind": "mutagen",
        "star": 0, "color": "#4ade80",
        "desc": "Разовый. Эволюция птицы 50 уровня с ★6. Звёзды и уровни не сбрасываются.",
    },
}

ITEM_ORDER = ["feather_silver", "feather_gold", "feather_diamond",
              "feather_platinum", "feather_ruby", "mutagen"]

MUTAGEN_PRICE = ITEMS["mutagen"]["price"]
EVOLVE_LEVEL = 50
EVOLVE_STARS = 6
EVO_TAG = "ЭВО"
UNIQUE_TAG = "УНИКАЛЬНАЯ"


# ═══════════════════════════════════════════════════════════════════════════
#  МОДИФИКАТОРЫ ПАССИВОК И ЭВОЛЮЦИЙ
#  hp_mul, dmg_mul, spd_mul        множители статов
#  dmg_taken_mul                   множитель входящего урона
#  feather_mul, xp_mul             множители наград
#  peck_mul                        множитель урона клевка (peck, flurry)
#  wounded_bonus                   +X урона по целям ниже 50% HP
#  cd_mul                          множитель КД всех способностей
#  dash_cd_mul                     множитель КД рывка
#  revive                          возрождение один раз за бой с долей HP
#  regen                           HP в секунду
#  pickup_heal_mul                 множитель лечения от аптечек
#  rage_dur_add                    +секунд к любой ярости
#  proj_speed_mul                  множитель скорости снарядов
#  knock_taken_mul                 множитель отбрасывания по птице
#  chain_extra                     +целей у цепных молний
#  magic_dmg_mul                   множитель урона магических способностей
#  aoe_mul                         множитель радиусов волн и кличей
#  reveal                          враги видны сквозь стены и на миникарте
#  flight                          птица летает (для наземных после эволюции)
#  glow                            сияние модели
# ═══════════════════════════════════════════════════════════════════════════

MOD_DEFAULTS = {
    "hp_mul": 1.0, "dmg_mul": 1.0, "spd_mul": 1.0, "dmg_taken_mul": 1.0,
    "feather_mul": 1.0, "xp_mul": 1.0, "peck_mul": 1.0, "wounded_bonus": 0.0,
    "cd_mul": 1.0, "dash_cd_mul": 1.0, "revive": 0.0, "regen": 0.0,
    "pickup_heal_mul": 1.0, "rage_dur_add": 0.0, "proj_speed_mul": 1.0,
    "knock_taken_mul": 1.0, "chain_extra": 0, "magic_dmg_mul": 1.0,
    "aoe_mul": 1.0, "reveal": False, "flight": False, "glow": False,
}

_MULT_KEYS = {"hp_mul", "dmg_mul", "spd_mul", "dmg_taken_mul", "feather_mul",
              "xp_mul", "peck_mul", "cd_mul", "dash_cd_mul", "pickup_heal_mul",
              "proj_speed_mul", "knock_taken_mul", "magic_dmg_mul", "aoe_mul"}
_ADD_KEYS = {"wounded_bonus", "regen", "rage_dur_add", "chain_extra"}
_MAX_KEYS = {"revive"}
_BOOL_KEYS = {"reveal", "flight", "glow"}


def merge_mods(*mod_dicts):
    """Сложить несколько наборов модификаторов в один полный словарь."""
    out = dict(MOD_DEFAULTS)
    for md in mod_dicts:
        if not md:
            continue
        for k, v in md.items():
            if k in _MULT_KEYS:
                out[k] *= v
            elif k in _ADD_KEYS:
                out[k] += v
            elif k in _MAX_KEYS:
                out[k] = max(out[k], v)
            elif k in _BOOL_KEYS:
                out[k] = out[k] or bool(v)
            else:
                out[k] = v
    return out


# ═══════════════════════════════════════════════════════════════════════════
#  ПТИЦЫ (22)
#
#  shape — подсказки для models.py:
#    body   round / slim / upright / long / tiny
#    neck   0..3 (длина шеи в сегментах)
#    beak   {"len", "hook", "thick"}
#    tail   short / fork / fan / wedge / long / arc5 / peacock / ribbons9 / stub / tuft
#    crest  0..6 (перья хохолка)
#    legs   длина лап (0.6..2.2)
#    wing   размах крыла
#    feat   особые детали: facial_disc, ear_tufts, cap, comb, wattle, bare_head,
#           ruff, cheeks, bib, knob, tiny_wings, flippers, moustache, gorget,
#           neck_sheen, eye_ring, spots, mask, cere, glow
# ═══════════════════════════════════════════════════════════════════════════

BIRDS = [
    # ── 1 ─────────────────────────────────────────────────────────────────
    {
        "id": "pigeon", "em": "🕊️", "name": "Сизый", "sp": "Голубь городской",
        "cls": "fighter", "wG": 1, "hp": 112, "dmg": 10, "spd": 13, "size": 1.0,
        "col": {"body": "#8a94a6", "belly": "#b9c0cc", "wing": "#6b7487",
                "beak": "#3a3a40", "accent": "#5fd3a0"},
        "lore": "Родился на карнизе ЖЭКа №7 и с тех пор считает весь Магистральск своей жилплощадью. "
                "Батон отбирает строго по понятиям: сначала крошки, потом уважение.",
        "abs": {"pk": "Клевок по батону", "ds": "Бросок с карниза", "at": "Плечом за крошку",
                "sp": "Курлык района", "ul": "Крепость из крошек", "hy": "Великая стена курлыка"},
        "abil": ["peck", "dash", "shove", "warcry", "fortress", "hyperwall"],
        "passive": {"name": "Свой на районе", "text": "Аптечки лечат на 15% сильнее.",
                    "mods": {"pickup_heal_mul": 1.15}},
        "ground": False, "dot": None, "can_evolve": True,
        "evo_text": "крылья из крошек стали стальными",
        "evo": {"name": "Сизый Сталь", "mods": {"hp_mul": 1.08, "dmg_mul": 1.08, "dmg_taken_mul": 0.95},
                "col": {"wing": "#9aa7bd", "accent": "#7dd3fc"}, "glow": "#7dd3fc"},
        "tag": "",
        "shape": {"body": "round", "neck": 0, "beak": {"len": 0.28, "hook": False, "thick": 0.10},
                  "tail": "wedge", "crest": 0, "legs": 0.8, "wing": 1.0,
                  "feat": ["neck_sheen", "eye_ring"]},
    },
    # ── 2 ─────────────────────────────────────────────────────────────────
    {
        "id": "sparrow", "em": "🐦", "name": "Чирик", "sp": "Воробей-шпана",
        "cls": "killer", "wG": 1, "hp": 88, "dmg": 10, "spd": 16, "size": 0.8,
        "col": {"body": "#8b5a2b", "belly": "#d9c3a0", "wing": "#6b4423",
                "beak": "#2b2b2b", "accent": "#2f2f2f"},
        "lore": "Держит в страхе три подъезда и хлебный ларёк у остановки. "
                "На стрелку прилетает с семью братьями, но дерётся всегда один — остальные «на шухере».",
        "abs": {"pk": "Клюв-заточка", "ds": "Шмыг за угол", "at": "Отравленная семка",
                "sp": "Был — и нету", "ul": "Шпана налетела", "hy": "Чума на оба ваших подъезда"},
        "abil": ["peck", "dash", "dotlunge", "shadowstep", "execstorm", "hyperdot"],
        "passive": {"name": "Шустрый", "text": "+8% скорости.", "mods": {"spd_mul": 1.08}},
        "ground": False, "dot": "poison", "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "",
        "shape": {"body": "round", "neck": 0, "beak": {"len": 0.22, "hook": False, "thick": 0.12},
                  "tail": "short", "crest": 0, "legs": 0.7, "wing": 0.95,
                  "feat": ["bib", "cheeks"]},
    },
    # ── 3 ─────────────────────────────────────────────────────────────────
    {
        "id": "tit", "em": "🐤", "name": "Зина", "sp": "Синица-ниндзя",
        "cls": "killer", "wG": 2, "hp": 96, "dmg": 11, "spd": 15, "size": 0.85,
        "col": {"body": "#4a6b8a", "belly": "#f5d033", "wing": "#3f5f86",
                "beak": "#222222", "accent": "#141414"},
        "lore": "Окончила курсы ниндзюцу при ДК «Металлург» по пенсионной скидке. "
                "Сало с форточки уносит так тихо, что бабки потом пишут заявление на домового.",
        "abs": {"pk": "Сюрикен-клюв", "ds": "Тень в форточке", "at": "Ядовитый укус сала",
                "sp": "Кунай с балкона", "ul": "Мельница из перьев", "hy": "Отравленное хокку"},
        "abil": ["peck", "dash", "dotlunge", "snipe", "spin", "hyperdot"],
        "passive": {"name": "Ниндзя-шаг", "text": "КД рывка −15%.", "mods": {"dash_cd_mul": 0.85}},
        "ground": False, "dot": "poison", "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "",
        "shape": {"body": "round", "neck": 0, "beak": {"len": 0.18, "hook": False, "thick": 0.09},
                  "tail": "long", "crest": 0, "legs": 0.7, "wing": 0.95,
                  "feat": ["cap", "cheeks", "bib"]},
    },
    # ── 4 ─────────────────────────────────────────────────────────────────
    {
        "id": "crow", "em": "🐦‍⬛", "name": "Каркуша", "sp": "Ворона-коллекторша",
        "cls": "fighter", "wG": 2, "hp": 120, "dmg": 11, "spd": 13, "size": 1.05,
        "col": {"body": "#2a2a33", "belly": "#3a3a46", "wing": "#1f1f28",
                "beak": "#34343a", "accent": "#6c5ce7"},
        "lore": "Работает в агентстве «Блестяшка-Кредит» и помнит каждого, кто брал в долг крышечку от «Боржоми». "
                "Долги выбивает вежливо: сначала каркает, потом выносит весь балкон.",
        "abs": {"pk": "Стук по долгу", "ds": "Визит без звонка", "at": "Плечо коллектора",
                "sp": "Претензия заказным", "ul": "Опись имущества", "hy": "Исполнительный лист"},
        "abil": ["peck", "dash", "shove", "snipe", "execstorm", "hypershot"],
        "passive": {"name": "Блестяшки", "text": "+25% перьев за бой.", "mods": {"feather_mul": 1.25}},
        "ground": False, "dot": None, "can_evolve": True,
        "evo_text": "глаза видят сквозь стены",
        "evo": {"name": "Каркуша Всевидящая", "mods": {"reveal": True, "dmg_mul": 1.06, "hp_mul": 1.05},
                "col": {"accent": "#a855f7"}, "glow": "#a855f7"},
        "tag": "",
        "shape": {"body": "slim", "neck": 1, "beak": {"len": 0.42, "hook": False, "thick": 0.14},
                  "tail": "wedge", "crest": 0, "legs": 1.0, "wing": 1.1,
                  "feat": ["neck_sheen"]},
    },
    # ── 5 ─────────────────────────────────────────────────────────────────
    {
        "id": "owl", "em": "🦉", "name": "Профессор", "sp": "Сова мудрая",
        "cls": "marksman", "wG": 3, "hp": 128, "dmg": 12, "spd": 12, "size": 1.1,
        "col": {"body": "#8b6b47", "belly": "#d8c4a2", "wing": "#6e5235",
                "beak": "#c9a23a", "accent": "#f5a524"},
        "lore": "Доцент кафедры ночной охоты, тридцать лет ставит мышам «незачёт». "
                "Читает лекции в три часа ночи и искренне не понимает, почему на них никто не ходит.",
        "abs": {"pk": "Указкой по лбу", "ds": "Внезапный коллоквиум", "at": "Зачётный выстрел",
                "sp": "Три вопроса по билету", "ul": "Сессия", "hy": "Отчисление"},
        "abil": ["peck", "dash", "snipe", "burst3", "arrowrain", "hypershot"],
        "passive": {"name": "Эрудит", "text": "+15% личного опыта.", "mods": {"xp_mul": 1.15}},
        "ground": False, "dot": None, "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "",
        "shape": {"body": "upright", "neck": 0, "beak": {"len": 0.18, "hook": True, "thick": 0.12},
                  "tail": "short", "crest": 0, "legs": 0.9, "wing": 1.15,
                  "feat": ["facial_disc", "ear_tufts", "spots"]},
    },
    # ── 6 ─────────────────────────────────────────────────────────────────
    {
        "id": "woodpecker", "em": "🔨", "name": "Ударник", "sp": "Дятел-перфоратор",
        "cls": "fighter", "wG": 2, "hp": 115, "dmg": 14, "spd": 13, "size": 0.95,
        "col": {"body": "#1f1f22", "belly": "#f0f0f0", "wing": "#18181b",
                "beak": "#9a9a9a", "accent": "#e0322b"},
        "lore": "Единственный в Магистральске, кто начинает ремонт в семь утра воскресенья — и делает это по любви. "
                "Соседи трижды вызывали участкового, но тот тоже оказался дятлом.",
        "abs": {"pk": "Перфоратор в субботу", "ds": "Срыв штукатурки", "at": "Очередь по стояку",
                "sp": "Капремонт", "ul": "Несущая стена", "hy": "Снос пятиэтажки"},
        "abil": ["peck", "dash", "flurry", "slam", "fortress", "hyperwall"],
        "passive": {"name": "Отбойник", "text": "+10% урона клювом.", "mods": {"peck_mul": 1.10}},
        "ground": False, "dot": None, "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "",
        "shape": {"body": "slim", "neck": 0, "beak": {"len": 0.5, "hook": False, "thick": 0.10},
                  "tail": "wedge", "crest": 1, "legs": 0.8, "wing": 1.0,
                  "feat": ["cap", "spots"]},
    },
    # ── 7 ─────────────────────────────────────────────────────────────────
    {
        "id": "penguin", "em": "🐧", "name": "Шкипер", "sp": "Пингвин-адмирал",
        "cls": "tank", "wG": 3, "hp": 165, "dmg": 11, "spd": 10, "size": 1.05,
        "col": {"body": "#1e2430", "belly": "#f4f4f4", "wing": "#1a1f29",
                "beak": "#f39c12", "accent": "#f1c40f"},
        "lore": "Командует флотилией из одной ванны и резиновой уточки, но приказы отдаёт как с крейсера. "
                "Летать отказывается принципиально: «Адмиралы не летают — адмиралы приказывают».",
        "abs": {"pk": "Удар кортиком", "ds": "Скольжение на пузе", "at": "Абордаж",
                "sp": "Залп главным калибром", "ul": "Ледокол", "hy": "Айсберг по курсу"},
        "abil": ["peck", "dash", "shove", "slam", "fortress", "hyperwall"],
        "passive": {"name": "Броня адмирала", "text": "−10% входящего урона.",
                    "mods": {"dmg_taken_mul": 0.90}},
        "ground": True, "dot": None, "can_evolve": True,
        "evo_text": "ласты стали крыльями",
        "evo": {"name": "Шкипер Авиаадмирал", "mods": {"flight": True, "hp_mul": 1.06, "spd_mul": 1.08},
                "col": {"wing": "#2b3a55", "accent": "#fde047"}, "glow": "#fde047"},
        "tag": "",
        "shape": {"body": "upright", "neck": 0, "beak": {"len": 0.3, "hook": False, "thick": 0.11},
                  "tail": "stub", "crest": 0, "legs": 0.6, "wing": 0.75,
                  "feat": ["flippers", "eye_ring"]},
    },
    # ── 8 ─────────────────────────────────────────────────────────────────
    {
        "id": "hawk", "em": "🎩", "name": "Барон", "sp": "Ястреб-аристократ",
        "cls": "killer", "wG": 4, "hp": 118, "dmg": 14, "spd": 16, "size": 1.1,
        "col": {"body": "#7a4a26", "belly": "#e8d6b8", "wing": "#5c3519",
                "beak": "#3a3a3a", "accent": "#d4a017"},
        "lore": "Потомственный барон из рода, что держал голубятню при обкоме. "
                "На охоту вылетает в монокле, а дичь называет исключительно «сударь».",
        "abs": {"pk": "Учтивый удар", "ds": "Выход в свет", "at": "Огненная дуэль",
                "sp": "Пике с моноклем", "ul": "Бал-маскарад в огне", "hy": "Родовое проклятие"},
        "abil": ["peck", "dash", "dotlunge", "dive", "execstorm", "hyperdot"],
        "passive": {"name": "Добивание по этикету", "text": "+12% урона по раненым (HP < 50%).",
                    "mods": {"wounded_bonus": 0.12}},
        "ground": False, "dot": "burn", "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "",
        "shape": {"body": "slim", "neck": 0, "beak": {"len": 0.26, "hook": True, "thick": 0.13},
                  "tail": "fan", "crest": 0, "legs": 1.0, "wing": 1.25,
                  "feat": ["cere", "spots"]},
    },
    # ── 9 ─────────────────────────────────────────────────────────────────
    {
        "id": "flamingo", "em": "🦩", "name": "Диско", "sp": "Фламинго-танцор",
        "cls": "healer", "wG": 3, "hp": 118, "dmg": 10, "spd": 13, "size": 1.15,
        "col": {"body": "#ff7eb6", "belly": "#ffb3d1", "wing": "#ff5c9d",
                "beak": "#f5e1e9", "accent": "#1c1c1c"},
        "lore": "Звезда дискотеки «Кому за 30» в ДК железнодорожников, стоит на одной ноге с 1987 года. "
                "Лечит не таблетками, а грувом — и, что обидно, работает.",
        "abs": {"pk": "Шпилька в такт", "ds": "Лунная походка", "at": "Медляк",
                "sp": "Диско-шар", "ul": "Белый танец", "hy": "Вечеринка до утра"},
        "abil": ["peck", "dash", "healp", "healnova", "teamheal", "hypeheal"],
        "passive": {"name": "Чувство ритма", "text": "−10% КД всех способностей.",
                    "mods": {"cd_mul": 0.90}},
        "ground": False, "dot": None, "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "",
        "shape": {"body": "slim", "neck": 3, "beak": {"len": 0.32, "hook": True, "thick": 0.12},
                  "tail": "short", "crest": 0, "legs": 2.2, "wing": 1.15,
                  "feat": []},
    },
    # ── 10 ────────────────────────────────────────────────────────────────
    {
        "id": "eagle", "em": "🦅", "name": "Император", "sp": "Орёл степной",
        "cls": "fighter", "wG": 5, "hp": 162, "dmg": 17, "spd": 14, "size": 1.35,
        "col": {"body": "#5a3a1f", "belly": "#7a5530", "wing": "#3e2814",
                "beak": "#e0b030", "accent": "#c8963e"},
        "lore": "Восседает на трубе ТЭЦ-2 и считает её троном степной империи. "
                "Указы издаёт клёкотом, а налоги собирает мышами — натурой.",
        "abs": {"pk": "Высочайший клевок", "ds": "Имперский бросок", "at": "Пике самодержца",
                "sp": "Указ о сносе", "ul": "Имперская подать", "hy": "Гнев самодержца"},
        "abil": ["peck", "dash", "dive", "slam", "execstorm", "hyperrage"],
        "passive": {"name": "Имперская стать", "text": "+10% здоровья.", "mods": {"hp_mul": 1.10}},
        "ground": False, "dot": None, "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "",
        "shape": {"body": "slim", "neck": 1, "beak": {"len": 0.34, "hook": True, "thick": 0.16},
                  "tail": "fan", "crest": 0, "legs": 1.0, "wing": 1.45,
                  "feat": ["cere"]},
    },
    # ── 11 ────────────────────────────────────────────────────────────────
    {
        "id": "hummingbird", "em": "⚡", "name": "Пуля", "sp": "Колибри-тролль",
        "cls": "killer", "wG": 5, "hp": 92, "dmg": 13, "spd": 19, "size": 0.65,
        "col": {"body": "#2ecc71", "belly": "#dff5e6", "wing": "#27ae60",
                "beak": "#1a1a1a", "accent": "#e84393"},
        "lore": "Делает восемьдесят взмахов в секунду и двести обидных комментариев в минуту. "
                "Залетает в форточку, выпивает весь компот и исчезает раньше, чем бабушка дотянется до тапка.",
        "abs": {"pk": "Укол троллинга", "ds": "Сверхзвуковой шмыг", "at": "Ледяной укол",
                "sp": "Где я? Тут я!", "ul": "Ливень хейта", "hy": "Заморозка чата"},
        "abil": ["peck", "dash", "dotlunge", "shadowstep", "arrowrain", "hyperdot"],
        "passive": {"name": "Турбо-моторчик", "text": "Рывок перезаряжается в 2 раза быстрее.",
                    "mods": {"dash_cd_mul": 0.5}},
        "ground": False, "dot": "frost", "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "",
        "shape": {"body": "tiny", "neck": 0, "beak": {"len": 0.6, "hook": False, "thick": 0.05},
                  "tail": "fork", "crest": 0, "legs": 0.5, "wing": 0.9,
                  "feat": ["gorget"]},
    },
    # ── 12 ────────────────────────────────────────────────────────────────
    {
        "id": "phoenix", "em": "🔥", "name": "Жар-Птица", "sp": "Феникс",
        "cls": "mage", "wG": 6, "hp": 148, "dmg": 16, "spd": 14, "size": 1.25,
        "col": {"body": "#ff6a1a", "belly": "#ffc23d", "wing": "#ff3d1f",
                "beak": "#ffd36b", "accent": "#fff2a8"},
        "lore": "Сгорала уже четыре раза, и каждый раз — из-за проводки в старом фонде. "
                "Управляющая компания выставляет ей счёт за вывоз пепла, но Жар-Птица просто возрождается и не платит.",
        "abs": {"pk": "Искра из клюва", "ds": "Огненный росчерк", "at": "Шаровая молния ЖКХ",
                "sp": "Вспышка в щитке", "ul": "Жар чужой жизни", "hy": "Звездопад из пепла"},
        "abil": ["peck", "dash", "bolt", "nova", "drain", "hypermeteor"],
        "passive": {"name": "Из пепла", "text": "Один раз за бой возрождается с 35% здоровья.",
                    "mods": {"revive": 0.35, "glow": True}},
        "ground": False, "dot": None, "can_evolve": False, "evo_text": "", "evo": None,
        "tag": UNIQUE_TAG, "start_stars": 6,
        "shape": {"body": "slim", "neck": 3, "beak": {"len": 0.3, "hook": True, "thick": 0.12},
                  "tail": "ribbons9", "crest": 6, "legs": 1.0, "wing": 1.5,
                  "feat": ["glow"]},
    },
    # ── 13 ────────────────────────────────────────────────────────────────
    {
        "id": "kiwi", "em": "🥝", "name": "Киви", "sp": "Киви-шпион",
        "cls": "killer", "wG": 3, "hp": 105, "dmg": 13, "spd": 14, "size": 0.8,
        "col": {"body": "#8a6a3e", "belly": "#a3824f", "wing": "#6f5430",
                "beak": "#d8c59a", "accent": "#3d2f1c"},
        "lore": "Агент под прикрытием, внедрён в Магистральск под видом фрукта на рынке. "
                "Клювом-зондом снимает отпечатки, показания счётчиков и пароли от соседского вай-фая.",
        "abs": {"pk": "Зонд в розетку", "ds": "Перебежка", "at": "Ядовитый жучок",
                "sp": "Легенда прикрытия", "ul": "Зачистка явки", "hy": "Операция «Кислый фрукт»"},
        "abil": ["peck", "dash", "dotlunge", "shadowstep", "spin", "hyperdot"],
        "passive": {"name": "Зонд-отмычка", "text": "+12% урона клювом.", "mods": {"peck_mul": 1.12}},
        "ground": True, "dot": "poison", "can_evolve": True,
        "evo_text": "зонд стал реактивным",
        "evo": {"name": "Киви Реактивный", "mods": {"flight": True, "dash_cd_mul": 0.8, "dmg_mul": 1.05},
                "col": {"beak": "#fb923c", "accent": "#ff6b1a"}, "glow": "#fb923c"},
        "tag": "",
        "shape": {"body": "round", "neck": 0, "beak": {"len": 0.7, "hook": False, "thick": 0.07},
                  "tail": "tuft", "crest": 0, "legs": 0.9, "wing": 0.4,
                  "feat": ["tiny_wings"]},
    },
    # ── 14 ────────────────────────────────────────────────────────────────
    {
        "id": "seagull", "em": "🐟", "name": "Базарная", "sp": "Чайка-торговка",
        "cls": "fighter", "wG": 2, "hp": 110, "dmg": 10, "spd": 14, "size": 1.0,
        "col": {"body": "#f2f4f7", "belly": "#ffffff", "wing": "#9aa5b4",
                "beak": "#f2c12e", "accent": "#e74c3c"},
        "lore": "Держит лучшее место у рыбного ряда и торгует тем, что сама же стащила с соседнего прилавка. "
                "Кричит так, что в Магистральске перестали заводить будильники.",
        "abs": {"pk": "Клевок за сдачу", "ds": "Налёт на прилавок", "at": "Локтем в очереди",
                "sp": "Три рыбины по цене двух", "ul": "Ор на весь рынок", "hy": "Базарный день"},
        "abil": ["peck", "dash", "shove", "burst3", "warcry", "hyperrage"],
        "passive": {"name": "Торговая жилка", "text": "+10% перьев за бой.", "mods": {"feather_mul": 1.10}},
        "ground": False, "dot": None, "can_evolve": True,
        "evo_text": "крик стал ультразвуком",
        "evo": {"name": "Базарная Ультразвук", "mods": {"aoe_mul": 1.30, "dmg_mul": 1.06},
                "col": {"wing": "#7dd3fc", "accent": "#22d3ee"}, "glow": "#22d3ee"},
        "tag": "",
        "shape": {"body": "slim", "neck": 1, "beak": {"len": 0.36, "hook": True, "thick": 0.12},
                  "tail": "short", "crest": 0, "legs": 1.0, "wing": 1.3,
                  "feat": []},
    },
    # ── 15 ────────────────────────────────────────────────────────────────
    {
        "id": "rooster", "em": "🐓", "name": "Рокки", "sp": "Петух-чемпион",
        "cls": "fighter", "wG": 2, "hp": 125, "dmg": 13, "spd": 13, "size": 1.0,
        "col": {"body": "#c0392b", "belly": "#7c2418", "wing": "#a0522d",
                "beak": "#f1c40f", "accent": "#ef2b2b"},
        "lore": "Чемпион области по боям без правил среди пернатых и по крику в 4:30 утра. "
                "Его шпоры в розыске в трёх курятниках, а гребень зарегистрирован как холодное оружие.",
        "abs": {"pk": "Джеб шпорой", "ds": "Петушиный наскок", "at": "Трёхударка",
                "sp": "Кукареку в 4:30", "ul": "Карусель на ринге", "hy": "Чемпионский пояс"},
        "abil": ["peck", "dash", "flurry", "warcry", "spin", "hyperrage"],
        "passive": {"name": "Утренний клич", "text": "Любая ярость длится на 1 с дольше.",
                    "mods": {"rage_dur_add": 1.0}},
        "ground": False, "dot": None, "can_evolve": True,
        "evo_text": "шпоры стали золотыми",
        "evo": {"name": "Рокки Золотые Шпоры", "mods": {"peck_mul": 1.15, "dmg_mul": 1.06, "hp_mul": 1.04},
                "col": {"beak": "#ffd700", "accent": "#ff3b3b"}, "glow": "#ffd700"},
        "tag": "",
        "shape": {"body": "upright", "neck": 1, "beak": {"len": 0.24, "hook": True, "thick": 0.12},
                  "tail": "arc5", "crest": 0, "legs": 1.3, "wing": 0.95,
                  "feat": ["comb", "wattle"]},
    },
    # ── 16 ────────────────────────────────────────────────────────────────
    {
        "id": "vulture", "em": "💀", "name": "Падальщик", "sp": "Стервятник-коллектор",
        "cls": "killer", "wG": 4, "hp": 120, "dmg": 14, "spd": 14, "size": 1.2,
        "col": {"body": "#3b2f2f", "belly": "#5a4a42", "wing": "#2a2020",
                "beak": "#d9c7a5", "accent": "#e8b4a0"},
        "lore": "Коллектор старой школы: приходит, когда у должника уже нет сил спорить. "
                "Кружит над объектом по три часа — ему не трудно, у него почасовая оплата.",
        "abs": {"pk": "Последний клевок", "ds": "Круг над должником", "at": "Трупный яд",
                "sp": "Повестка с неба", "ul": "Распродажа имущества", "hy": "Последнее предупреждение"},
        "abil": ["peck", "dash", "dotlunge", "snipe", "execstorm", "hypershot"],
        "passive": {"name": "Чует слабость", "text": "+20% урона по раненым (HP < 50%).",
                    "mods": {"wounded_bonus": 0.20}},
        "ground": False, "dot": "poison", "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "",
        "shape": {"body": "slim", "neck": 2, "beak": {"len": 0.32, "hook": True, "thick": 0.15},
                  "tail": "short", "crest": 0, "legs": 1.1, "wing": 1.5,
                  "feat": ["bare_head", "ruff"]},
    },
    # ── 17 ────────────────────────────────────────────────────────────────
    {
        "id": "peacock", "em": "🦚", "name": "Мажор", "sp": "Павлин-выставочный",
        "cls": "mage", "wG": 4, "hp": 150, "dmg": 11, "spd": 11, "size": 1.15,
        "col": {"body": "#1f5fbf", "belly": "#1b4f9e", "wing": "#8a6d3b",
                "beak": "#c8b89a", "accent": "#22c55e"},
        "lore": "Сын замначальника ЖКХ, распускает хвост даже перед лифтом. "
                "Магию изучал на платных курсах — диплом настоящий, знания под вопросом.",
        "abs": {"pk": "Клевок свысока", "ds": "Выход на подиум", "at": "Блеск понтов",
                "sp": "Цепь от ювелира", "ul": "Папина крыша", "hy": "Звонок отцу"},
        "abil": ["peck", "dash", "bolt", "chain", "ward", "hypernova"],
        "passive": {"name": "Связи наверху", "text": "−10% входящего урона.",
                    "mods": {"dmg_taken_mul": 0.90}},
        "ground": False, "dot": None, "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "",
        "shape": {"body": "upright", "neck": 2, "beak": {"len": 0.22, "hook": False, "thick": 0.1},
                  "tail": "peacock", "crest": 5, "legs": 1.3, "wing": 1.0,
                  "feat": ["neck_sheen"]},
    },
    # ── 18 ────────────────────────────────────────────────────────────────
    {
        "id": "swan", "em": "🦢", "name": "Белая", "sp": "Лебедь-хранительница",
        "cls": "healer", "wG": 3, "hp": 125, "dmg": 10, "spd": 13, "size": 1.2,
        "col": {"body": "#f8f9fb", "belly": "#ffffff", "wing": "#e8ecf2",
                "beak": "#f97316", "accent": "#111111"},
        "lore": "Охраняет пруд в парке Магистральска строже любого вахтёра: без пропуска даже утку не пустит. "
                "Лечит всех, но шипит так, что сначала хочется оплатить лечение.",
        "abs": {"pk": "Строгий щипок", "ds": "Взлёт с пруда", "at": "Пёрышко на ранку",
                "sp": "Лебединая песня", "ul": "Взмах вахтёра", "hy": "Лебединое озеро"},
        "abil": ["peck", "dash", "healp", "healnova", "gust", "hypeheal"],
        "passive": {"name": "Тихая гавань", "text": "Восстанавливает 1.5 HP в секунду.",
                    "mods": {"regen": 1.5}},
        "ground": False, "dot": None, "can_evolve": True,
        "evo_text": "перья светятся",
        "evo": {"name": "Белая Сияющая", "mods": {"regen": 1.0, "hp_mul": 1.06, "glow": True},
                "col": {"wing": "#f0fbff", "accent": "#fde68a"}, "glow": "#e0f7ff"},
        "tag": "",
        "shape": {"body": "long", "neck": 3, "beak": {"len": 0.3, "hook": False, "thick": 0.12},
                  "tail": "short", "crest": 0, "legs": 0.8, "wing": 1.4,
                  "feat": ["knob"]},
    },
    # ── 19 ────────────────────────────────────────────────────────────────
    {
        "id": "falcon", "em": "🎯", "name": "Сапсан", "sp": "Сокол-снайпер",
        "cls": "marksman", "wG": 4, "hp": 105, "dmg": 14, "spd": 17, "size": 1.0,
        "col": {"body": "#4a5568", "belly": "#e6e2d6", "wing": "#2d3748",
                "beak": "#f6c445", "accent": "#111827"},
        "lore": "Самая быстрая птица в мире, а в Магистральске — ещё и единственная, кто успевает на электричку. "
                "Стреляет без промаха, но на работу всё равно опаздывает: заходит на цель по третьему кругу.",
        "abs": {"pk": "Тычок в прицел", "ds": "Скоростной заход", "at": "Выстрел со шпиля",
                "sp": "Пике 320 км/ч", "ul": "Огневой рубеж", "hy": "Свист над крышами"},
        "abil": ["peck", "dash", "snipe", "dive", "arrowrain", "hypershot"],
        "passive": {"name": "Глаз-алмаз", "text": "Снаряды летят на 15% быстрее.",
                    "mods": {"proj_speed_mul": 1.15}},
        "ground": False, "dot": None, "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "",
        "shape": {"body": "slim", "neck": 0, "beak": {"len": 0.24, "hook": True, "thick": 0.12},
                  "tail": "wedge", "crest": 0, "legs": 0.9, "wing": 1.35,
                  "feat": ["moustache", "cere", "eye_ring"]},
    },
    # ── 20 ────────────────────────────────────────────────────────────────
    {
        "id": "goose", "em": "🪿", "name": "Гусь", "sp": "Гусь-гусь",
        "cls": "tank", "wG": 3, "hp": 158, "dmg": 12, "spd": 10, "size": 1.1,
        "col": {"body": "#f0f0ea", "belly": "#ffffff", "wing": "#d9d9d0",
                "beak": "#f28c28", "accent": "#f28c28"},
        "lore": "Гусь. Просто гусь — и этого достаточно, чтобы весь двор обходил песочницу стороной. "
                "Почтальон, участковый и даже управдом ходят по его территории только с разрешения и с батоном.",
        "abs": {"pk": "Щипок за щиколотку", "ds": "Бег с шеей вперёд", "at": "Гусиный таран",
                "sp": "Га-га-гром", "ul": "Шипение по фронту", "hy": "Гусиная стена"},
        "abil": ["peck", "dash", "shove", "slam", "gust", "hyperwall"],
        "passive": {"name": "Неуступчивость", "text": "Отбрасывание по нему слабее на 40%.",
                    "mods": {"knock_taken_mul": 0.60}},
        "ground": False, "dot": None, "can_evolve": True,
        "evo_text": "шипение стало боевым кличем",
        "evo": {"name": "Гусь Боевой", "mods": {"dmg_mul": 1.08, "dmg_taken_mul": 0.94, "rage_dur_add": 1.0},
                "col": {"beak": "#ff6a00", "accent": "#ef4444"}, "glow": "#f97316"},
        "tag": "",
        "shape": {"body": "long", "neck": 2, "beak": {"len": 0.34, "hook": False, "thick": 0.14},
                  "tail": "short", "crest": 0, "legs": 0.9, "wing": 1.25,
                  "feat": []},
    },
    # ── 21 ────────────────────────────────────────────────────────────────
    {
        "id": "cacatua", "em": "🦜", "name": "Какаду", "sp": "Какаду-артист",
        "cls": "mage", "wG": 3, "hp": 116, "dmg": 11, "spd": 14, "size": 1.05,
        "col": {"body": "#f5f5f0", "belly": "#fffef5", "wing": "#ecece2",
                "beak": "#2b2b2b", "accent": "#ffd60a"},
        "lore": "Выступает в подземном переходе с репертуаром из трёх песен и одного неприличного слова. "
                "Голос усилил магией, и теперь его концерты слышно в соседней области.",
        "abs": {"pk": "Клевок под бит", "ds": "Выход на бис", "at": "Акустическая цепь",
                "sp": "Дроп басов", "ul": "Фанера", "hy": "Хит всех времён"},
        "abil": ["peck", "dash", "chain", "nova", "ward", "hyperchain"],
        "passive": {"name": "Звуковая магия", "text": "Цепные молнии бьют на 1 цель больше.",
                    "mods": {"chain_extra": 1}},
        "ground": False, "dot": None, "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "НОВИНКА",
        "shape": {"body": "upright", "neck": 0, "beak": {"len": 0.22, "hook": True, "thick": 0.2},
                  "tail": "wedge", "crest": 6, "legs": 0.9, "wing": 1.1,
                  "feat": ["eye_ring"]},
    },
    # ── 22 ────────────────────────────────────────────────────────────────
    {
        "id": "sych", "em": "🌙", "name": "Сыч", "sp": "Сыч-ночник",
        "cls": "mage", "wG": 2, "hp": 98, "dmg": 11, "spd": 16, "size": 0.85,
        "col": {"body": "#6b5a45", "belly": "#cbbd9f", "wing": "#54463a",
                "beak": "#d9c48a", "accent": "#ffd23f"},
        "lore": "Сидит дома, ни с кем не общается — классический сыч, только с дипломом мага. "
                "Ночью колдует при свете луны и монитора, а днём пишет жалобы на шум соседей.",
        "abs": {"pk": "Тычок из темноты", "ds": "Ночной вылет", "at": "Лунный сгусток",
                "sp": "Высасывание вай-фая", "ul": "Цепь бессонницы", "hy": "Полнолуние"},
        "abil": ["peck", "dash", "bolt", "drain", "chain", "hypernova"],
        "passive": {"name": "Лунная магия", "text": "+10% урона магических способностей.",
                    "mods": {"magic_dmg_mul": 1.10}},
        "ground": False, "dot": None, "can_evolve": False, "evo_text": "", "evo": None,
        "tag": "НОВИНКА",
        "shape": {"body": "upright", "neck": 0, "beak": {"len": 0.15, "hook": True, "thick": 0.1},
                  "tail": "short", "crest": 0, "legs": 0.8, "wing": 1.05,
                  "feat": ["facial_disc", "spots"]},
    },
]

BIRD_BY_ID = {b["id"]: b for b in BIRDS}
BIRD_ORDER = [b["id"] for b in BIRDS]
EVOLVABLE = [b["id"] for b in BIRDS if b["can_evolve"]]


# ── скины ──────────────────────────────────────────────────────────────────
#  col — частичная замена цветов; glow — цвет свечения; particles — частицы

SKINS = {
    "hummingbird": [
        {"id": "default", "name": "Обычный", "col": {}},
        {"id": "jacobin", "name": "Якобин",
         "col": {"body": "#1f8a5b", "belly": "#f5f5f5", "wing": "#1b7a50", "accent": "#1e4fd8"}},
        {"id": "selasphorus", "name": "Селасфорус",
         "col": {"body": "#c8642b", "belly": "#f2e2d0", "wing": "#a64f20", "accent": "#ff5a1f"}},
        {"id": "aurora", "name": "Аврора",
         "col": {"body": "#7b5cff", "belly": "#c7f2ff", "wing": "#5b8cff", "accent": "#ff4fd8"},
         "glow": "#22d3ee"},
        {"id": "ruby", "name": "Рубин",
         "col": {"body": "#be123c", "belly": "#ffe4e6", "wing": "#9f1239", "accent": "#fbbf24"},
         "glow": "#fb7185"},
    ],
    "phoenix": [
        {"id": "flame", "name": "Пламя",
         "col": {"body": "#ff6a1a", "belly": "#ffc23d", "wing": "#ff3d1f",
                 "beak": "#ffd36b", "accent": "#fff2a8"},
         "glow": "#ffb020", "particles": ["#ff8a00", "#ffd000", "#ff3d00", "#fff2a8"]},
        {"id": "frost", "name": "Холод",
         "col": {"body": "#4fc3ff", "belly": "#d6f4ff", "wing": "#2a8cff",
                 "beak": "#e8fbff", "accent": "#ffffff"},
         "glow": "#8be9ff", "particles": ["#a5f3fc", "#e0f2fe", "#38bdf8", "#ffffff"]},
        {"id": "umbra", "name": "Тень",
         "col": {"body": "#4c1d95", "belly": "#9333ea", "wing": "#2e1065",
                 "beak": "#c4b5fd", "accent": "#f5d0fe"},
         "glow": "#a855f7", "particles": ["#a855f7", "#7c3aed", "#e879f9", "#f5d0fe"]},
    ],
}

# v3.10: у каждой птицы минимум 2 облика — обычный + один особый
_EXTRA_SKINS = {
    "pigeon": {"id": "mail", "name": "Почтовый",
               "col": {"body": "#eef0f4", "belly": "#ffffff", "wing": "#d6dbe4",
                       "beak": "#e0a4a4", "accent": "#38bdf8"}},
    "sparrow": {"id": "track", "name": "Спортивный",
                "col": {"body": "#2b3a67", "belly": "#f1f5f9", "wing": "#1e2a4a",
                        "beak": "#1a1a1a", "accent": "#f8fafc"}},
    "tit": {"id": "azure", "name": "Лазоревка",
            "col": {"body": "#3b82f6", "belly": "#fde047", "wing": "#2563eb",
                    "accent": "#0f172a"}},
    "crow": {"id": "albino", "name": "Альбинос",
             "col": {"body": "#e5e7eb", "belly": "#f3f4f6", "wing": "#d1d5db",
                     "beak": "#fca5a5", "accent": "#ef4444"}},
    "owl": {"id": "snowy", "name": "Полярная",
            "col": {"body": "#f5f5f4", "belly": "#ffffff", "wing": "#e7e5e4",
                    "beak": "#1c1917", "accent": "#facc15"}},
    "woodpecker": {"id": "green", "name": "Зелёный",
                   "col": {"body": "#4d7c0f", "belly": "#d9f99d", "wing": "#3f6212",
                           "accent": "#dc2626"}},
    "penguin": {"id": "emperor", "name": "Императорский",
                "col": {"body": "#111827", "belly": "#fff7ed", "wing": "#0b1220",
                        "beak": "#f97316", "accent": "#fb923c"}},
    "hawk": {"id": "night", "name": "Ночной барон",
             "col": {"body": "#1e1b2e", "belly": "#c4b5fd", "wing": "#14111f",
                     "accent": "#e9d5ff"}, "glow": "#a78bfa"},
    "flamingo": {"id": "neon", "name": "Неон",
                 "col": {"body": "#a855f7", "belly": "#f0abfc", "wing": "#9333ea",
                         "beak": "#fdf4ff", "accent": "#0f0f0f"}, "glow": "#e879f9"},
    "eagle": {"id": "gold", "name": "Золотой",
              "col": {"body": "#b8860b", "belly": "#daa520", "wing": "#8b6508",
                      "beak": "#fff3b0", "accent": "#ffd700"},
              "glow": "#ffd54a", "particles": ["#ffd700", "#fff3b0", "#f59e0b", "#ffffff"]},
    "kiwi": {"id": "golden", "name": "Золотой киви",
             "col": {"body": "#a16207", "belly": "#ca8a04", "wing": "#854d0e",
                     "beak": "#fef08a", "accent": "#422006"}},
    "seagull": {"id": "storm", "name": "Штормовая",
                "col": {"body": "#64748b", "belly": "#cbd5e1", "wing": "#334155",
                        "beak": "#fbbf24", "accent": "#f97316"}},
    "rooster": {"id": "coal", "name": "Угольный",
                "col": {"body": "#151515", "belly": "#1f2937", "wing": "#064e3b",
                        "beak": "#facc15", "accent": "#dc2626"}},
    "vulture": {"id": "king", "name": "Королевский",
                "col": {"body": "#f1f5f9", "belly": "#e2e8f0", "wing": "#1e293b",
                        "beak": "#f97316", "accent": "#f43f5e"}},
    "peacock": {"id": "white", "name": "Белый",
                "col": {"body": "#f8fafc", "belly": "#ffffff", "wing": "#e2e8f0",
                        "beak": "#e7e5e4", "accent": "#cbd5e1"}, "glow": "#e0f2fe"},
    "swan": {"id": "black", "name": "Чёрный лебедь",
             "col": {"body": "#18181b", "belly": "#27272a", "wing": "#0b0b0f",
                     "beak": "#dc2626", "accent": "#f8fafc"}},
    "falcon": {"id": "gyr", "name": "Кречет",
               "col": {"body": "#e5e7eb", "belly": "#f8fafc", "wing": "#9ca3af",
                       "beak": "#facc15", "accent": "#374151"}},
    "goose": {"id": "grey", "name": "Серый",
              "col": {"body": "#78716c", "belly": "#d6d3d1", "wing": "#57534e",
                      "beak": "#f97316", "accent": "#fb923c"}},
    "cacatua": {"id": "galah", "name": "Гала",
                "col": {"body": "#f472b6", "belly": "#fbcfe8", "wing": "#9ca3af",
                        "beak": "#f5f5f4", "accent": "#fda4af"}},
    "sych": {"id": "moon", "name": "Лунный",
             "col": {"body": "#475569", "belly": "#cbd5e1", "wing": "#334155",
                     "beak": "#e2e8f0", "accent": "#93c5fd"}, "glow": "#bfdbfe"},
}
for _bid, _sk in _EXTRA_SKINS.items():
    SKINS.setdefault(_bid, [{"id": "default", "name": "Обычный", "col": {}}]).append(_sk)
del _bid, _sk

DEFAULT_SKIN = [{"id": "default", "name": "Обычный", "col": {}}]


def get_bird(bird_id):
    return BIRD_BY_ID[bird_id]


def bird_skins(bird_id):
    return SKINS.get(bird_id, DEFAULT_SKIN)


def bird_colors(bird_id, skin_index=0, evolved=False):
    """Итоговые цвета птицы с учётом скина и эволюции. Возвращает dict + glow + particles."""
    b = BIRD_BY_ID[bird_id]
    col = dict(b["col"])
    skins = bird_skins(bird_id)
    skin = skins[clamp(int(skin_index), 0, len(skins) - 1)]
    col.update(skin.get("col", {}))
    glow = skin.get("glow")
    particles = list(skin.get("particles", []))
    if evolved and b.get("evo"):
        col.update(b["evo"].get("col", {}))
        glow = glow or b["evo"].get("glow")
    col["glow"] = glow
    col["particles"] = particles
    return col


# ── профили анимации ─────────────────────────────────────────────────────
#  f/a — множители частоты и амплитуды взмахов; glide — доля времени в парении;
#  soar — парит крыльями «галочкой» (хищники, чайка); gull — крыло-«чайка»;
#  bound — «ныряющий» полёт мелких (пачка взмахов → крылья прижаты);
#  elegant — плавный асимметричный мах (Жар-Птица, лебедь); flutter — суетливый;
#  dart — пикирует, полностью сложив крылья; hover — зависание колибри;
#  walk — походка (hop/bob/waddle/strut/stilt/scurry/sidestep); look — как часто
#  оглядывается; swivel — поворот головы почти назад; trail — шлейф в полёте.
ANIM_DEFAULT = {"f": 1.0, "a": 1.0, "glide": 0.0, "walk": "strut", "look": 1.0}
ANIM_STYLES = {
    "pigeon": {"f": 1.0, "a": 1.0, "glide": 0.15, "walk": "bob"},
    "sparrow": {"f": 1.45, "a": 0.9, "bound": True, "walk": "hop", "look": 1.6, "tail_f": 2.2},
    "tit": {"f": 1.5, "a": 0.9, "bound": True, "walk": "hop", "look": 1.8, "tail_f": 2.4, "tail_a": 1.6},
    "crow": {"f": 0.8, "a": 1.1, "glide": 0.3, "walk": "strut", "look": 0.9, "trail": "crow"},
    "owl": {"f": 0.62, "a": 1.25, "glide": 0.45, "walk": "waddle", "look": 0.5, "swivel": True},
    "woodpecker": {"f": 1.15, "a": 1.0, "bound": True, "walk": "hop", "look": 1.2, "tap": True},
    "penguin": {"f": 1.3, "a": 1.0, "walk": "waddle", "look": 0.8},
    "hawk": {"f": 0.75, "a": 1.1, "glide": 0.5, "soar": True, "look": 0.7, "trail": "wind"},
    "flamingo": {"f": 0.85, "a": 1.05, "glide": 0.25, "walk": "stilt", "look": 0.6},
    "eagle": {"f": 0.55, "a": 1.2, "glide": 0.65, "soar": True, "look": 0.6, "trail": "wind"},
    "hummingbird": {"hover": True, "walk": "hop", "look": 2.2, "trail": "spark"},
    "phoenix": {"f": 0.42, "a": 1.35, "glide": 0.5, "elegant": True, "walk": "stilt", "look": 0.5,
                "trail": "fire"},
    "kiwi": {"walk": "scurry", "look": 1.4},
    "seagull": {"f": 0.7, "a": 1.0, "glide": 0.6, "soar": True, "gull": True, "look": 1.0},
    "rooster": {"f": 1.35, "a": 1.25, "flutter": True, "walk": "strut", "look": 1.1},
    "vulture": {"f": 0.45, "a": 1.05, "glide": 0.75, "soar": True, "walk": "waddle", "look": 0.6,
                "trail": "dust"},
    "peacock": {"f": 0.9, "a": 1.1, "glide": 0.2, "walk": "strut", "look": 0.8, "trail": "shimmer"},
    "swan": {"f": 0.7, "a": 1.2, "glide": 0.3, "elegant": True, "walk": "waddle", "look": 0.5,
             "trail": "sparkle"},
    "falcon": {"f": 1.05, "a": 0.95, "glide": 0.3, "dart": True, "look": 1.0, "trail": "wind"},
    "goose": {"f": 0.85, "a": 1.15, "glide": 0.12, "walk": "waddle", "look": 0.9},
    "cacatua": {"f": 1.05, "a": 1.05, "glide": 0.1, "walk": "sidestep", "look": 1.3, "crest": True},
    "sych": {"f": 0.95, "a": 1.15, "glide": 0.3, "walk": "hop", "look": 0.8, "swivel": True},
}

# особые черты анимации, каждая — +1 балл контента
ANIM_TRAITS = ("bound", "soar", "gull", "elegant", "flutter", "dart", "hover", "swivel", "tap", "crest")
BUY_SP_PER_RARITY = 1000        # покупка за свободный опыт: 1000 × редкость
BUY_FEATHERS_PER_POINT = 1000   # покупка за перья: 1000 × балл контента


def bird_content(bird_id):
    """Баллы контента птицы: скины + анимации + развитие. → (всего, {части})."""
    b = BIRD_BY_ID[bird_id]
    st = ANIM_STYLES.get(bird_id, {})
    skins = len(bird_skins(bird_id))
    anims = 2                                           # полёт + походка
    anims += sum(1 for k in ANIM_TRAITS if st.get(k))
    anims += 1 if st.get("trail") else 0                 # свой шлейф
    anims += 1 if st.get("glide", 0.0) >= 0.3 else 0     # парение
    anims += 1 if int(b["shape"].get("neck", 0)) >= 2 else 0   # вытягивание длинной шеи
    dev = 1 + (2 if b.get("can_evolve") else 0)          # звёзды/уровни + эволюция
    parts = {"skins": skins, "anims": anims, "dev": dev}
    return skins + anims + dev, parts


def bird_price(bird_id):
    """Цена прямой покупки: {'sp': …, 'feathers': …, 'points': …}."""
    b = BIRD_BY_ID[bird_id]
    pts, parts = bird_content(bird_id)
    return {"sp": BUY_SP_PER_RARITY * int(b["wG"]), "feathers": BUY_FEATHERS_PER_POINT * pts,
            "points": pts, "parts": parts}


def birds_by_rarity(rarity):
    return [b["id"] for b in BIRDS if b["wG"] == rarity]


def birds_by_class(cls):
    return [b["id"] for b in BIRDS if b["cls"] == cls]


def start_stars(bird_id):
    return BIRD_BY_ID[bird_id].get("start_stars", 1)


def can_fly(bird_id, evolved=False):
    b = BIRD_BY_ID[bird_id]
    if not b["ground"]:
        return True
    return bool(evolved and b.get("evo") and b["evo"]["mods"].get("flight"))


def bird_mods(bird_id, evolved=False):
    """Полный набор модификаторов: пассивка + эволюция."""
    b = BIRD_BY_ID[bird_id]
    mods = [b["passive"].get("mods", {})]
    if evolved and b.get("evo"):
        mods.append(b["evo"].get("mods", {}))
    return merge_mods(*mods)


def bird_display_name(bird_id, evolved=False):
    b = BIRD_BY_ID[bird_id]
    if evolved and b.get("evo"):
        return b["evo"]["name"]
    return b["name"]


def bird_ability(bird_id, slot_index):
    """(тип, название у птицы) для слота."""
    b = BIRD_BY_ID[bird_id]
    return b["abil"][slot_index], b["abs"][SLOT_KEYS[slot_index]]


def evolution_line(bird_id):
    b = BIRD_BY_ID[bird_id]
    if not b["can_evolve"]:
        return ""
    return f"Эволюционировал — {b['evo_text']}"


# ═══════════════════════════════════════════════════════════════════════════
#  ФОРМУЛЫ СТАТОВ
# ═══════════════════════════════════════════════════════════════════════════

SPEED_LEVEL_BONUS = 3.0  # до +3 единиц скорости за уровни


def stat_hp(bird_id, level=1, stars=1, evolved=False):
    b = BIRD_BY_ID[bird_id]
    m = bird_mods(bird_id, evolved)
    v = (b["hp"] * CLASSES[b["cls"]]["hp"]
         * (1 + 0.045 * (level - 1)) * (1 + 0.12 * (stars - 1)) * m["hp_mul"])
    return round(v)


def stat_dmg(bird_id, level=1, stars=1, evolved=False):
    b = BIRD_BY_ID[bird_id]
    m = bird_mods(bird_id, evolved)
    v = (b["dmg"] * CLASSES[b["cls"]]["dmg"]
         * (1 + 0.05 * (level - 1)) * (1 + 0.10 * (stars - 1)) * m["dmg_mul"])
    return round(v, 1)


def stat_spd(bird_id, level=1, stars=1, evolved=False):
    b = BIRD_BY_ID[bird_id]
    m = bird_mods(bird_id, evolved)
    lvl_bonus = SPEED_LEVEL_BONUS * (level - 1) / (MAX_LEVEL - 1)
    v = (b["spd"] * CLASSES[b["cls"]]["spd"] + lvl_bonus) * m["spd_mul"]
    return round(v, 2)


def compute_stats(bird_id, level=1, stars=1, evolved=False):
    hp = stat_hp(bird_id, level, stars, evolved)
    dmg = stat_dmg(bird_id, level, stars, evolved)
    spd = stat_spd(bird_id, level, stars, evolved)
    return {"hp": hp, "dmg": dmg, "spd": spd, "power": power_rating(hp, dmg, spd)}


def power_rating(hp, dmg, spd):
    """Единое число «силы» для сортировки карточек и подбора ботов."""
    return int(round(hp * 0.6 + dmg * 9.0 + spd * 6.0))


# Шкалы стат-баров в ангаре (макс. значения при 50 ур. ★6)
STAT_BAR_MAX = {"hp": 900.0, "dmg": 110.0, "spd": 30.0}


def stat_bar_fraction(stat, value):
    return clamp(value / STAT_BAR_MAX[stat], 0.0, 1.0)


def ability_cooldown(ab_type, mods):
    cd = ABILITIES[ab_type]["cd"] * mods["cd_mul"]
    if ab_type == "dash":
        cd *= mods["dash_cd_mul"]
    return round(cd, 2)


def ability_damage(ab_type, dmg_stat, mods):
    """Базовый урон способности до учёта статусов цели."""
    a = ABILITIES[ab_type]
    v = dmg_stat * a["mult"]
    if a.get("is_peck") or ab_type == "flurry":
        v *= mods["peck_mul"]
    if a.get("magic"):
        v *= mods["magic_dmg_mul"]
    return v


def ability_radius(ab_type, mods, key="radius"):
    a = ABILITIES[ab_type]
    r = a.get(key, 0.0)
    if a["kind"] in ("aoe", "heal") and key in ("radius", "pulse_radius"):
        r *= mods["aoe_mul"]
    return r


def chain_targets(ab_type, mods):
    return ABILITIES[ab_type].get("targets", 0) + int(mods["chain_extra"])


def rage_duration(base, mods):
    return base + mods["rage_dur_add"]


def outgoing_damage(base, attacker_mods, attacker_status=(), target_hp_frac=1.0,
                    target_marked=False):
    """Урон с учётом ярости/фокуса атакующего, метки и бонуса по раненым."""
    v = base
    if "rage" in attacker_status:
        v *= 1 + RAGE_DMG_BONUS
    if target_marked:
        v *= 1 + MARK_DMG_BONUS
    if target_hp_frac < WOUNDED_THRESHOLD:
        v *= 1 + attacker_mods["wounded_bonus"]
    return v


def incoming_damage(amount, target_mods, target_status=(), tank_block=False):
    """Входящий урон с учётом пассивки, барьера и блока танка (до щита)."""
    v = amount * target_mods["dmg_taken_mul"]
    if "ward" in target_status:
        v *= 1 - WARD_REDUCE
    if tank_block:
        v *= 1 - CLASSES["tank"]["skill"]["reduce"]
    return v


# ═══════════════════════════════════════════════════════════════════════════
#  ПРОКАЧКА: УРОВНИ, ЗВЁЗДЫ, ЭВОЛЮЦИЯ
#  Каждая функция возвращает (можно: bool, причина/подсказка: str)
# ═══════════════════════════════════════════════════════════════════════════

def can_level_up(level, stars, bird_xp):
    cap = level_cap(stars)
    if level >= MAX_LEVEL:
        return False, MAX_LEVEL_TEXT
    if level >= cap:
        return False, f"Кап {cap} ур. для ★{stars}. Нужна следующая звезда"
    cost = level_cost(level)
    if bird_xp < cost:
        return False, f"Нужно {cost} опыта птицы (есть {int(bird_xp)})"
    return True, f"Повысить до {level + 1} ур. за {cost} опыта"


def is_level_maxed(level):
    return level >= MAX_LEVEL


def star_requirement(next_star):
    return STAR_REQUIREMENTS.get(next_star)


def can_star_up(level, stars, sp, items):
    """items — dict {item_id: count}."""
    if stars >= MAX_STARS:
        return False, "Максимум звёзд"
    req = STAR_REQUIREMENTS[stars + 1]
    missing = []
    if level < req["level"]:
        missing.append(f"ур. {req['level']}")
    if sp < req["sp"]:
        missing.append(f"{req['sp']} SP")
    if items.get(req["item"], 0) < 1:
        missing.append(ITEMS[req["item"]]["name"])
    if missing:
        return False, f"Для ★{stars + 1} нужно: " + ", ".join(missing)
    return True, f"Получить ★{stars + 1} ({STARS[stars + 1]['name']})"


def can_evolve(bird_id, level, stars, mutagens, evolved):
    b = BIRD_BY_ID[bird_id]
    if not b["can_evolve"]:
        return False, "Эта птица не эволюционирует"
    if evolved:
        return False, evolution_line(bird_id)
    missing = []
    if level < EVOLVE_LEVEL:
        missing.append(f"ур. {EVOLVE_LEVEL}")
    if stars < EVOLVE_STARS:
        missing.append(f"★{EVOLVE_STARS}")
    if mutagens < 1:
        missing.append("🧬 Мутаген")
    if missing:
        return False, "Для эволюции нужно: " + ", ".join(missing)
    return True, f"Эволюция: {b['evo_text']}"


def next_goal_hint(bird_id, level, stars, bird_xp, sp, items, mutagens, evolved):
    """Подсказка на экране результатов: что дальше прокачать."""
    b = BIRD_BY_ID[bird_id]
    cap = level_cap(stars)
    if level < cap:
        need = level_cost(level) - bird_xp
        if need > 0:
            return f"До {level + 1} ур.: ещё {int(need)} опыта птицы"
        return f"Можно повысить уровень до {level + 1} — загляните в «Прокачку»"
    if stars < MAX_STARS:
        ok, txt = can_star_up(level, stars, sp, items)
        if ok:
            return f"Готово к ★{stars + 1}! Загляните в «Прокачку»"
        return txt
    if b["can_evolve"] and not evolved:
        ok, txt = can_evolve(bird_id, level, stars, mutagens, evolved)
        return "Готово к эволюции! 🧬" if ok else txt
    if level >= MAX_LEVEL:
        return f"{bird_display_name(bird_id, evolved)} — {MAX_LEVEL_TEXT.lower()}. Легенда района."
    return "Продолжайте в том же духе!"


# ═══════════════════════════════════════════════════════════════════════════
#  ЯЙЦА, ПИТИ, ДУБЛИКАТЫ
# ═══════════════════════════════════════════════════════════════════════════

EGG_ORDER = ["common", "rare", "epic", "legendary"]

EGGS = {
    "common": {
        "name": "Обычное яйцо", "price": 100, "min_rarity": 1,
        "weights": {1: 62.0, 2: 26.0, 3: 9.0, 4: 2.4, 5: 0.5, 6: 0.1},
        "shell": "#e9e1cf", "spots": "#b8a98a", "glow": "#fef3c7",
        "desc": "Гарант ★1. Классика двора.",
    },
    "rare": {
        "name": "Редкое яйцо", "price": 350, "min_rarity": 1,
        "weights": {1: 30.0, 2: 36.0, 3: 22.0, 4: 9.0, 5: 2.4, 6: 0.6},
        "shell": "#7dd3fc", "spots": "#0284c7", "glow": "#22d3ee",
        "desc": "Гарант ★1, но шансы заметно лучше.",
    },
    "epic": {
        "name": "Эпическое яйцо", "price": 700, "min_rarity": 2,
        "weights": {2: 40.0, 3: 35.0, 4: 17.0, 5: 6.0, 6: 2.0},
        "shell": "#c084fc", "spots": "#6d28d9", "glow": "#b07aff",
        "desc": "Гарант ★2. Пахнет приключениями.",
    },
    "legendary": {
        "name": "Легендарное яйцо", "price": 1200, "min_rarity": 3,
        "weights": {3: 50.0, 4: 32.0, 5: 13.5, 6: 4.5},
        "shell": "#fcd34d", "spots": "#d97706", "glow": "#fbbf24",
        "desc": "Гарант ★3. Тёплое, как батарея в январе.",
    },
}

# Общие пити-счётчики: гарантированная редкость не позже N-го открытия
PITY = {4: 50, 5: 150, 6: 300}

# Награда за дубликат по редкости: (перья, SP)
DUPLICATE_REWARD = {1: (30, 15), 2: (50, 25), 3: (90, 45), 4: (160, 80), 5: (300, 140), 6: (600, 300)}


def new_pity():
    return {str(t): 0 for t in PITY}


def pity_progress(pity):
    """Для панели прогресс-баров: [(редкость, текущее, порог), ...]."""
    return [(t, int(pity.get(str(t), 0)), PITY[t]) for t in sorted(PITY)]


def _weighted_choice(weights, rng):
    total = sum(weights.values())
    r = rng.random() * total
    acc = 0.0
    for k in sorted(weights):
        acc += weights[k]
        if r <= acc:
            return k
    return max(weights)


def roll_egg(egg_id, pity, rng=None):
    """
    Открыть яйцо. pity — dict {'4': n, '5': n, '6': n} (не изменяется).
    Возвращает {'rarity', 'bird', 'pity' (новый), 'forced' (сработавший пити или 0)}.
    """
    rng = rng or random
    egg = EGGS[egg_id]
    counts = {t: int(pity.get(str(t), 0)) + 1 for t in PITY}
    forced = 0
    for t in sorted(PITY, reverse=True):
        if counts[t] >= PITY[t]:
            forced = t
            break
    rarity = _weighted_choice(egg["weights"], rng)
    rarity = max(rarity, egg["min_rarity"])
    if forced and rarity < forced:
        rarity = forced
    else:
        forced = 0
    while not birds_by_rarity(rarity) and rarity > 1:
        rarity -= 1
    for t in PITY:
        if rarity >= t:
            counts[t] = 0
    bird = rng.choice(birds_by_rarity(rarity))
    return {"rarity": rarity, "bird": bird,
            "pity": {str(t): counts[t] for t in PITY}, "forced": forced}


def duplicate_reward(rarity):
    f, s = DUPLICATE_REWARD[rarity]
    return {"feathers": f, "sp": s}


def duplicate_text(rarity):
    r = duplicate_reward(rarity)
    return f"Дубликат! +{r['feathers']} перьев, +{r['sp']} SP"


# Фазы кинематика вылупления (секунды от начала) — для ui.py
HATCH_TIMELINE = {
    "drop": 0.0,        # падение в гнездо
    "land": 0.55,
    "shake1": 0.7,
    "crack1": 1.25,     # первые трещины
    "shake2": 1.5,
    "crack2": 2.0,      # трещины растут, добавляются новые
    "shake3": 2.25,
    "crack3": 2.7,
    "flash": 3.15,      # вспышка
    "silhouette": 3.3,  # силуэт
    "color": 3.9,       # проявление в цвет
    "name": 4.6,        # имя и звёзды
    "result": 5.4,      # плашка «Дубликат!» / «Новая птица!»
    "end": 6.2,
}


# ═══════════════════════════════════════════════════════════════════════════
#  ЛОМАЮЩИЕСЯ ОБЪЕКТЫ И ПИКАПЫ
# ═══════════════════════════════════════════════════════════════════════════

BREAKABLES = {
    "crate": {
        "name": "Ящик", "hp": 30, "size": (1.4, 1.4, 1.4), "color": "#a16207",
        "drops": {"feather": 0.55, "medkit": 0.25, "stamina": 0.10, "shield": 0.05},
        "sfx": "break",
    },
    "barrel": {
        "name": "Бочка", "hp": 40, "size": (1.1, 1.5, 1.1), "color": "#7c2d12",
        "drops": {"feather": 0.45, "medkit": 0.30, "stamina": 0.15, "shield": 0.05},
        "sfx": "break",
    },
    "tv": {
        "name": "Телевизор", "hp": 25, "size": (1.3, 1.0, 0.9), "color": "#334155",
        "drops": {"feather": 0.60, "medkit": 0.20, "shield": 0.10},
        "sfx": "break",
    },
}

PICKUPS = {
    "feather": {"name": "Перья", "icon": "🪶", "color": "#fbbf24", "amount": 6,
                "desc": "+6 перьев к награде за бой"},
    "medkit":  {"name": "Аптечка", "icon": "✚", "color": "#4ade80", "heal_pct": 0.35,
                "desc": "Лечит 35% здоровья"},
    "stamina": {"name": "Энергетик", "icon": "⚡", "color": "#22d3ee", "amount": 100,
                "desc": "Полная стамина"},
    "shield":  {"name": "Пузырь", "icon": "🛡️", "color": "#93c5fd", "shield_pct": 0.25, "dur": 6.0,
                "desc": "Щит на 25% здоровья на 6 с"},
}

PICKUP_RESPAWN = 25.0      # сек — свободные пикапы на карте
BREAKABLE_RESPAWN = 40.0   # сек — ящики восстанавливаются (кроме дуэли)


# ═══════════════════════════════════════════════════════════════════════════
#  КАРТЫ (10)
# ═══════════════════════════════════════════════════════════════════════════

MAP_ORDER = ["city", "canyon", "night", "depot", "lake", "mirage", "harbor", "pump", "crossing", "heatline"]

MAPS = {
    "city": {
        "name": "Крыши Магистральска", "icon": "🏙️",
        "desc": "Плотная сетка домов, узкие переулки и широкий проспект с золотой статуей феникса.",
        "radius": 120.0, "ceiling": 75.0,
        "sky_top": "#1e3a8a", "sky_bottom": "#fb923c", "fog": "#6b5b7a", "fog_density": 0.006,
        "ground": "#2b2f3a", "light": "#ffe2c2", "ambient": "#4a4a6a", "sun_dir": (0.6, -1.0, 0.3),
        "palette": ["#64748b", "#94a3b8", "#a8a29e", "#78716c", "#9ca3af", "#b45309", "#57534e"],
        "particles": "dust", "particle_color": "#fde68a", "time": "sunset",
        "gen": {"block": 22.0, "street": 8.0, "alley": 3.5, "height": (8.0, 44.0),
                "avenue_width": 22.0, "statue": "phoenix_gold", "roof_props": True,
                "antennas": True, "water_towers": 6},
        "breakables": {"crate": 14, "barrel": 8, "tv": 6}, "pickups": 16,
        "modes": ["br", "carpet", "casual5", "waves"],
    },
    "canyon": {
        "name": "Каньон Каркуш", "icon": "🏜️",
        "desc": "Слот-каньоны, плоские месы, пальмы и три оазиса. В центре — статуя.",
        "radius": 135.0, "ceiling": 80.0,
        "sky_top": "#38bdf8", "sky_bottom": "#fde68a", "fog": "#e8c9a0", "fog_density": 0.004,
        "ground": "#c2763a", "light": "#fff1d6", "ambient": "#8a6a50", "sun_dir": (-0.4, -1.0, 0.5),
        "palette": ["#b45309", "#c2410c", "#d97706", "#9a3412", "#ea580c", "#a16207"],
        "particles": "sand", "particle_color": "#fcd9a5", "time": "day",
        "gen": {"mesas": 10, "mesa_height": (12.0, 34.0), "slot_canyons": 4, "slot_depth": 18.0,
                "oases": 3, "palms": 34, "rocks": 40, "statue": "crow_stone", "noise_scale": 0.025,
                "noise_amp": 6.0},
        "breakables": {"crate": 12, "barrel": 10, "tv": 4}, "pickups": 16,
        "modes": ["br", "carpet", "casual5", "waves"],
    },
    "night": {
        "name": "Неоновая Чаща", "icon": "🌲",
        "desc": "Ночной хвойный лес, светящиеся грибы, звёзды и огромная луна.",
        "radius": 115.0, "ceiling": 70.0,
        "sky_top": "#020617", "sky_bottom": "#1e1b4b", "fog": "#0b1030", "fog_density": 0.012,
        "ground": "#14281f", "light": "#a5b4fc", "ambient": "#1e2a50", "sun_dir": (0.3, -1.0, -0.6),
        "palette": ["#14532d", "#166534", "#065f46", "#0f3d2e", "#1a4d36"],
        "particles": "fireflies", "particle_color": "#a3e635", "time": "night",
        "gen": {"trees": 150, "tree_height": (8.0, 22.0), "mushrooms": 80,
                "mushroom_colors": ["#22d3ee", "#f472b6", "#a3e635", "#c084fc"],
                "stars": 350, "moon": True, "rocks": 30, "noise_scale": 0.03, "noise_amp": 4.0},
        "breakables": {"crate": 12, "barrel": 8, "tv": 6}, "pickups": 16,
        "modes": ["br", "carpet", "casual5", "waves"],
    },
    "depot": {
        "name": "Депо Магистраль", "icon": "🚆",
        "desc": "Сортировочная станция: платформы, пути, вагоны, фонари, ограждение и вокзал.",
        "radius": 115.0, "ceiling": 65.0,
        "sky_top": "#475569", "sky_bottom": "#cbd5e1", "fog": "#8592a6", "fog_density": 0.007,
        "ground": "#3f3f46", "light": "#f1f5f9", "ambient": "#4b5563", "sun_dir": (0.5, -1.0, 0.2),
        "palette": ["#b91c1c", "#1d4ed8", "#15803d", "#a16207", "#525252", "#0f766e"],
        "particles": "smoke", "particle_color": "#d4d4d8", "time": "overcast",
        "gen": {"lanes": ["platform", "track", "track", "track", "platform",
                          "track", "track", "track", "platform"],
                "lane_width": {"platform": 8.0, "track": 5.0}, "wagons": 16,
                "wagon_len": 14.0, "lamps": 18, "fence": True, "station": True,
                "signals": 8, "containers": 10},
        "breakables": {"crate": 16, "barrel": 10, "tv": 4}, "pickups": 16,
        "modes": ["br", "carpet", "casual5", "waves"],
    },
    "lake": {
        "name": "Озеро Туманов", "icon": "🌫️",
        "desc": "Озёра в густом тумане, невысокие деревья и ЛЭП — на провода можно сесть, током не бьёт.",
        "radius": 125.0, "ceiling": 70.0,
        "sky_top": "#64748b", "sky_bottom": "#cbd5e1", "fog": "#aab4c3", "fog_density": 0.022,
        "ground": "#3f5a3a", "light": "#e2e8f0", "ambient": "#5b6b7a", "sun_dir": (0.2, -1.0, 0.4),
        "palette": ["#3f6212", "#4d7c0f", "#365314", "#557a46"],
        "particles": "mist", "particle_color": "#e2e8f0", "time": "fog",
        "gen": {"lakes": 3, "lake_radius": (16.0, 30.0), "water": "#3b6b8a", "trees": 70,
                "tree_height": (4.0, 9.0), "power_lines": 3, "pylons_per_line": 6,
                "pylon_height": 22.0, "wires_perch": True, "wires_shock": False, "reeds": 60,
                "noise_scale": 0.02, "noise_amp": 3.0},
        "breakables": {"crate": 12, "barrel": 8, "tv": 5}, "pickups": 16,
        "modes": ["br", "carpet", "casual5", "waves"],
    },
    "mirage": {
        "name": "Миражск", "icon": "🕌",
        "desc": "Пустынный городок: площадь с колодцем, дворец визиря, крытый базар, "
                "галереи арок и старые телевизоры в лавках. Арена соревновательных матчей.",
        "radius": 95.0, "ceiling": 55.0,
        "sky_top": "#0ea5e9", "sky_bottom": "#fef3c7", "fog": "#f1d9b0", "fog_density": 0.005,
        "ground": "#d6b98c", "light": "#fff7e6", "ambient": "#9a8466", "sun_dir": (-0.5, -1.0, -0.3),
        "palette": ["#e7d3ad", "#d9bf8f", "#c9a66b", "#efe2c8", "#b8956a"],
        "particles": "sand", "particle_color": "#fde7c3", "time": "day",
        # Оригинальная раскладка: две базы на севере и юге, три маршрута между ними.
        "gen": {
            "zones": [
                {"id": "well",    "name": "Площадь Колодца", "center": (0, 0),    "size": (26, 26)},
                {"id": "palace",  "name": "Дворец Визиря",   "center": (-40, 10), "size": (24, 30)},
                {"id": "bazaar",  "name": "Крытый Базар",    "center": (40, -6),  "size": (22, 34)},
                {"id": "gallery", "name": "Галерея Арок",    "center": (18, 30),  "size": (30, 10)},
                {"id": "north",   "name": "Северный Двор",   "center": (0, 62),   "size": (40, 22)},
                {"id": "south",   "name": "Южный Двор",      "center": (0, -62),  "size": (40, 22)},
                {"id": "tvshop",  "name": "Лавка Телемастера", "center": (-22, -32), "size": (16, 14)},
            ],
            "arches": 9, "domes": 5, "towers": 3, "awnings": 14, "tvs_decor": 12,
            "wall_height": (6.0, 14.0), "team_spawns": {"A": (0, 74), "B": (0, -74)},
        },
        "breakables": {"crate": 12, "barrel": 8, "tv": 10}, "pickups": 14,
        "modes": ["casual5", "comp", "wingman", "duel", "premier"],
    },
    "harbor": {
        "name": "Порт Сизый", "icon": "⚓",
        "desc": "Вечерний порт: контейнерный двор в центре, склад №7 на западе, причал с кранами и "
                "сухогрузом на востоке. Вторая арена соревновательных матчей.",
        "radius": 95.0, "ceiling": 55.0,
        "sky_top": "#312e81", "sky_bottom": "#fb923c", "fog": "#9a7f8f", "fog_density": 0.0055,
        "ground": "#4b5563", "light": "#ffd9b0", "ambient": "#5b5f7a", "sun_dir": (0.75, -0.55, 0.2),
        "palette": ["#b91c1c", "#1d4ed8", "#15803d", "#c2410c", "#0f766e", "#a16207", "#6d28d9"],
        "particles": "mist", "particle_color": "#fde7d6", "time": "sunset",
        # Оригинальная раскладка: базы на севере и юге, три маршрута — склад, двор, причал.
        "gen": {
            "zones": [
                {"id": "yard",   "name": "Контейнерный двор", "center": (0, 0),    "size": (30, 44)},
                {"id": "store",  "name": "Склад №7",          "center": (-40, 0),  "size": (22, 40)},
                {"id": "pier",   "name": "Причал",            "center": (50, 0),   "size": (14, 80)},
                {"id": "office", "name": "Контора порта",     "center": (-22, 36), "size": (14, 12)},
                {"id": "fish",   "name": "Рыбный ряд",        "center": (24, -36), "size": (18, 12)},
                {"id": "north",  "name": "Северные ворота",   "center": (0, 64),   "size": (40, 20)},
                {"id": "south",  "name": "Южные ворота",      "center": (0, -64),  "size": (40, 20)},
            ],
            "sea_x": 57.0, "water": "#1e5a7a", "team_spawns": {"A": (0, 74), "B": (0, -74)},
        },
        "breakables": {"crate": 14, "barrel": 10, "tv": 4}, "pickups": 14,
        "modes": ["casual5", "comp", "wingman", "duel", "premier"],
    },
    # ── карты «Плана Хот-Спот»: симметричные базы на севере и юге, точки в центре
    "pump": {
        "name": "Водокачка", "icon": "🗼",
        "desc": "Заводской двор, одна точка под огромной водонапорной башней. Кто держит башню — держит матч.",
        "radius": 80.0, "ceiling": 60.0,
        "sky_top": "#0284c7", "sky_bottom": "#e0f2fe", "fog": "#c7dbe8", "fog_density": 0.005,
        "ground": "#4b5320", "light": "#fff7e6", "ambient": "#6b7a86", "sun_dir": (0.4, -1.0, 0.35),
        "palette": ["#7f1d1d", "#92400e", "#57534e", "#1e3a8a", "#3f3f46", "#365314"],
        "particles": "dust", "particle_color": "#fef3c7", "time": "day",
        "gen": {"points": [{"id": "A", "name": "Башня", "pos": (0.0, 0.0), "r": 11.0}],
                "team_spawns": {"A": (0, 64), "B": (0, -64)}, "noise_scale": 0.02, "noise_amp": 1.2},
        "breakables": {"crate": 10, "barrel": 10, "tv": 2}, "pickups": 12,
        "modes": ["hotspot", "casual5"], "points": 1,
    },
    "crossing": {
        "name": "Переправа", "icon": "🌉",
        "desc": "Сухое русло делит карту пополам. Две точки — на старом каменном и на железном мосту.",
        "radius": 92.0, "ceiling": 62.0,
        "sky_top": "#1d4ed8", "sky_bottom": "#fde68a", "fog": "#d6c7a1", "fog_density": 0.005,
        "ground": "#6b7a3a", "light": "#fff1d6", "ambient": "#7a7058", "sun_dir": (-0.5, -1.0, 0.25),
        "palette": ["#a8a29e", "#78716c", "#57534e", "#b45309", "#15803d"],
        "particles": "dust", "particle_color": "#fde68a", "time": "day",
        "gen": {"points": [{"id": "A", "name": "Каменный мост", "pos": (-38.0, 0.0), "r": 9.0},
                           {"id": "B", "name": "Железный мост", "pos": (38.0, 0.0), "r": 9.0}],
                "team_spawns": {"A": (0, 74), "B": (0, -74)}, "river_width": 22.0, "river_depth": 7.0,
                "water": "#3b7a9a", "trees": 40, "noise_scale": 0.025, "noise_amp": 2.0},
        "breakables": {"crate": 12, "barrel": 8, "tv": 3}, "pickups": 14,
        "modes": ["hotspot", "casual5"], "points": 2,
    },
    "heatline": {
        "name": "Теплотрасса", "icon": "🏭",
        "desc": "Зимний микрорайон: трубы теплотрассы, гаражи и панельки. Три точки — A, B и C.",
        "radius": 100.0, "ceiling": 60.0,
        "sky_top": "#64748b", "sky_bottom": "#e2e8f0", "fog": "#cbd5e1", "fog_density": 0.009,
        "ground": "#e5edf5", "light": "#f8fafc", "ambient": "#7b8aa0", "sun_dir": (0.3, -1.0, 0.5),
        "palette": ["#94a3b8", "#cbd5e1", "#a1a1aa", "#b45309", "#0f766e", "#7c2d12"],
        "particles": "snow", "particle_color": "#ffffff", "time": "overcast",
        "gen": {"points": [{"id": "A", "name": "Котельная", "pos": (-46.0, 4.0), "r": 9.0},
                           {"id": "B", "name": "Гаражи", "pos": (0.0, 0.0), "r": 9.0},
                           {"id": "C", "name": "Ворота трубы", "pos": (46.0, -4.0), "r": 9.0}],
                "team_spawns": {"A": (0, 82), "B": (0, -82)}, "noise_scale": 0.02, "noise_amp": 1.5},
        "breakables": {"crate": 14, "barrel": 8, "tv": 6}, "pickups": 16,
        "modes": ["hotspot", "casual5"], "points": 3,
    },
}


def mode_base(mode_id):
    """Базовый режим: у тренировочных копий («p_comp») — исходный («comp»)."""
    return MODES.get(mode_id, {}).get("base", mode_id)


def maps_for_mode(mode_id):
    md = MODES.get(mode_id, {})
    if md.get("practice"):
        return list(MAP_ORDER)          # тренировка: все карты в любом режиме
    base = mode_base(mode_id)
    return [m for m in MAP_ORDER if base in MAPS[m]["modes"]]


# ═══════════════════════════════════════════════════════════════════════════
#  РЕЖИМЫ И СЛОЖНОСТИ
# ═══════════════════════════════════════════════════════════════════════════

MODE_ORDER = ["br", "carpet", "hotspot", "casual5", "comp", "wingman", "duel", "premier", "waves"]

MODES = {
    # ── ОБЫЧНЫЙ: на интерес, полный хаос
    "br": {
        "name": "Баттл-Рояль", "short": "Баттл-Рояль", "icon": "👑", "cat": "casual",
        "players": 12, "teams": 0, "zone": "br", "chaos": True,
        "desc": "Обычная королевская битва: 12 птиц, сужающаяся красная зона, остаётся одна.",
        "reward_base": 40, "win_bonus": 60,
    },
    "carpet": {
        "name": "План «Ковёр»", "short": "Ковёр", "icon": "🧶", "cat": "casual",
        "players": 10, "teams": 0, "zone": "br", "chaos": True, "no_flight": True,
        "desc": "Полный запрет полётов — только ходьба по поверхности. Пингвины и киви здесь короли: "
                "+15% здоровья и урона, +10% скорости.",
        "reward_base": 40, "win_bonus": 60,
        "ground_bonus": {"hp_mul": 1.15, "dmg_mul": 1.15, "spd_mul": 1.10},
    },
    "hotspot": {
        "name": "План «Хот-Спот»", "short": "Хот-Спот", "icon": "📍", "cat": "casual",
        "players": 10, "teams": 2, "zone": None, "chaos": True, "hotspot": True,
        "respawn": 5.0, "time_limit": 180.0,
        "desc": "5×5, удержание точек на особых картах (1, 2 или 3 точки). Побеждает команда, "
                "дольше всех державшая точки. Возрождение на базе через 5 секунд.",
        "reward_base": 45, "win_bonus": 60,
    },
    "casual5": {
        "name": "Обычный 5×5", "short": "5×5", "icon": "🤝", "cat": "casual",
        "players": 10, "teams": 2, "zone": "round", "rounds": 3, "halftime": False, "round_time": 75.0,
        "chaos": True,
        "desc": "Командный бой 5×5 попроще: до 3 побед, без смены сторон и без звания. "
                "Хаос-мод включён: перьепады, аптечный дождь, метеориты.",
        "reward_base": 45, "win_bonus": 60,
    },
    # ── СОРЕВНОВАТЕЛЬНЫЙ: на звания и рейтинг, только с Hyper Bird
    "comp": {
        "name": "Соревновательный", "short": "Соревновательный", "icon": "🏆", "cat": "competitive",
        "players": 10, "teams": 2, "zone": "round", "rounds": 4, "halftime": True, "round_time": 80.0,
        "ranked": "rank",
        "desc": "Классика 5×5 по раундам: до 4 побед, смена сторон в перерыве. Победы поднимают звание.",
        "reward_base": 50, "win_bonus": 80,
    },
    "wingman": {
        "name": "Напарники", "short": "Напарники", "icon": "🤜", "cat": "competitive",
        "players": 4, "teams": 2, "zone": "round", "rounds": 4, "halftime": True, "round_time": 65.0,
        "ranked": "rank",
        "desc": "2×2 по раундам, до 4 побед. Отдельное звание для напарников.",
        "reward_base": 40, "win_bonus": 60,
    },
    "duel": {
        "name": "Дуэль", "short": "Дуэль", "icon": "⚔️", "cat": "competitive",
        "players": 2, "teams": 2, "zone": "round", "rounds": 3, "halftime": False, "round_time": 45.0,
        "duel_arena": 0.55, "ranked": "rank",
        "desc": "1×1 по раундам, до 3 побед. В каждом раунде после 45 секунд — внезапная смерть.",
        "reward_base": 35, "win_bonus": 50,
    },
    "premier": {
        "name": "Премьер", "short": "Премьер", "icon": "💎", "cat": "competitive",
        "players": 10, "teams": 2, "zone": "round", "rounds": 5, "halftime": True, "round_time": 85.0,
        "ranked": "elo",
        "desc": "5×5 до 5 побед на рейтинг Эло вместо звания. Принято считать важнейшим режимом.",
        "reward_base": 60, "win_bonus": 100,
    },
    # ── ТРЕНИРОВКА
    "waves": {
        "name": "Нашествие", "short": "Нашествие", "icon": "🌊", "cat": "practice",
        "players": 1, "teams": 0, "zone": None,
        "desc": "Волны врагов всё злее, каждые 5 волн — босс. Держитесь сколько сможете.",
        "reward_base": 25, "win_bonus": 0, "practice": True,
    },
}

# Тренировка: копия каждого режима — на любой карте, без званий и Эло
PRACTICE_MODES = []
for _m in ["br", "carpet", "hotspot", "casual5", "comp", "wingman", "duel", "premier"]:
    _pm = dict(MODES[_m])
    _pm.pop("ranked", None)
    _pm.update({"cat": "practice", "base": _m, "practice": True,
                "desc": _pm["desc"] + " Тренировка: любая карта, без влияния на звание."})
    MODES["p_" + _m] = _pm
    PRACTICE_MODES.append("p_" + _m)
del _m, _pm

MODE_CATEGORIES = [
    {"id": "casual", "name": "ОБЫЧНЫЙ", "icon": "🎉",
     "desc": "Игра на интерес и чтобы расслабиться: события хаоса, перьепады, метеориты. Без рейтинга.",
     "modes": ["br", "carpet", "hotspot", "casual5"]},
    {"id": "competitive", "name": "СОРЕВНОВАТЕЛЬНЫЙ", "icon": "🏆",
     "desc": "Серьёзная игра на звания и Эло. Только для владельцев статуса Hyper Bird.",
     "modes": ["comp", "wingman", "duel", "premier"], "hyper": True},
    {"id": "practice", "name": "ТРЕНИРОВКА", "icon": "🎯",
     "desc": "Все режимы на всех картах и волны ботов — отработать птицу без риска для звания.",
     "modes": ["waves"] + PRACTICE_MODES},
]
CATEGORY_BY_ID = {c["id"]: c for c in MODE_CATEGORIES}


def mode_category(mode_id):
    return MODES.get(mode_id, MODES["br"])["cat"]


def is_team_mode(mode_id):
    return MODES.get(mode_id, {}).get("teams", 0) > 0


def is_round_mode(mode_id):
    return MODES.get(mode_id, {}).get("zone") == "round"


# ── Hyper Bird: аналог прайм-статуса, подписка за перья ─────────────────────
HYPER = {
    "name": "Hyper Bird", "icon": "⚡", "price": 1000, "duration": 3600.0, "color": "#facc15",
    "feather_bonus": 0.10,
    "perks": ["Доступ к Соревновательному, Напарникам, Дуэли и Премьеру",
              "Звания и рейтинг Эло", "+10% перьев за любой бой", "Золотой значок в ангаре"],
}


def fmt_hms(seconds):
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s_ = divmod(rem, 60)
    return f"{h}:{m:02d}:{s_:02d}" if h else f"{m}:{s_:02d}"


# ── Звания (Соревновательный, Напарники, Дуэль) ───────────────────────────────
RANKS = [
    ("Птенец I", "#a8a29e"), ("Птенец II", "#a8a29e"), ("Птенец III", "#a8a29e"),
    ("Слёток I", "#94a3b8"), ("Слёток II", "#94a3b8"), ("Слёток III", "#94a3b8"),
    ("Перелётный I", "#60a5fa"), ("Перелётный II", "#60a5fa"), ("Перелётный III", "#60a5fa"),
    ("Сокол-страж", "#34d399"), ("Сокол-мастер", "#34d399"), ("Ястреб-ас", "#2dd4bf"),
    ("Орёл I", "#a78bfa"), ("Орёл II", "#a78bfa"), ("Королевский Беркут", "#f472b6"),
    ("Верховный Феникс", "#fb923c"), ("Глобальный Альбатрос", "#facc15"),
]
RANK_CALIBRATION = 3            # матчей до первого звания
RANK_GAIN = (28, 38)            # очков за победу (+ бонус за разницу раундов)
RANK_LOSS = (18, 26)            # очков за поражение


def rank_info(state):
    """state: {"rank", "rp", "played"} → (название, цвет, текст прогресса)."""
    if state.get("played", 0) < RANK_CALIBRATION:
        n = state.get("played", 0)
        return "Без звания", "#64748b", f"Калибровка {n}/{RANK_CALIBRATION}"
    r = int(clamp(state.get("rank", 0), 0, len(RANKS) - 1))
    name, c = RANKS[r]
    if r == len(RANKS) - 1:
        return name, c, "Высшее звание"
    return name, c, f"{int(state.get('rp', 0))}/100 до повышения"


def rank_difficulty(state):
    r = state.get("rank", 3) if state.get("played", 0) >= RANK_CALIBRATION else 3
    if r < 5:
        return "easy"
    if r < 11:
        return "normal"
    return "hard"


def rank_update(state, won, rounds_for, rounds_against, rng=None):
    """Изменить звание после матча. Возвращает (новое состояние, список сообщений)."""
    rng = rng or random
    st = dict(state)
    msgs = []
    st["played"] = st.get("played", 0) + 1
    st["wins"] = st.get("wins", 0) + (1 if won else 0)
    if st["played"] <= RANK_CALIBRATION:
        if st["played"] == RANK_CALIBRATION:
            st["rank"] = 2 + st["wins"] * 2
            st["rp"] = 30
            msgs.append(f"Калибровка завершена: звание «{RANKS[st['rank']][0]}»")
        return st, msgs
    diff = abs(rounds_for - rounds_against)
    if won:
        st["rp"] = st.get("rp", 0) + rng.randint(*RANK_GAIN) + diff * 3
        while st["rp"] >= 100 and st["rank"] < len(RANKS) - 1:
            st["rp"] -= 100
            st["rank"] += 1
            msgs.append(f"Повышение звания: «{RANKS[st['rank']][0]}»!")
        if st["rank"] == len(RANKS) - 1:
            st["rp"] = min(st["rp"], 100)
    else:
        st["rp"] = st.get("rp", 0) - rng.randint(*RANK_LOSS) - diff * 2
        if st["rp"] < 0:
            if st["rank"] > 0:
                st["rank"] -= 1
                st["rp"] += 100
                msgs.append(f"Звание понижено: «{RANKS[st['rank']][0]}»")
            else:
                st["rp"] = 0
    return st, msgs


def new_rank_state():
    return {"rank": 0, "rp": 0, "played": 0, "wins": 0}


# ── Премьер: рейтинг Эло ────────────────────────────────────────────────────
ELO_START = 1000
ELO_K = 56
ELO_CALIBRATION = 3
ELO_TIERS = [(0, "#9ca3af"), (1000, "#7dd3fc"), (1500, "#3b82f6"), (2000, "#a855f7"),
             (2500, "#ec4899"), (3000, "#ef4444"), (3500, "#fbbf24")]


def elo_color(elo):
    c = ELO_TIERS[0][1]
    for lo, col in ELO_TIERS:
        if elo >= lo:
            c = col
    return c


def elo_info(state):
    if state.get("played", 0) < ELO_CALIBRATION:
        return "- - - -", "#64748b", f"Калибровка {state.get('played', 0)}/{ELO_CALIBRATION}"
    e = int(state.get("elo", ELO_START))
    best = int(state.get("best", e))
    return f"{e:,}".replace(",", " "), elo_color(e), f"Лучший: {best:,}".replace(",", " ")


def elo_difficulty(state):
    e = state.get("elo", ELO_START)
    if e < 1300:
        return "easy"
    if e < 2200:
        return "normal"
    return "hard"


def elo_update(state, won, rounds_for, rounds_against, rng=None):
    """Эло против виртуального рейтинга команды соперников."""
    rng = rng or random
    st = dict(state)
    me = st.get("elo", ELO_START)
    opp = me + rng.uniform(-160, 160)
    exp = 1.0 / (1.0 + 10 ** ((opp - me) / 400.0))
    delta = ELO_K * ((1.0 if won else 0.0) - exp) + (rounds_for - rounds_against) * 2
    if st.get("played", 0) < ELO_CALIBRATION:
        delta *= 2.0
    delta = int(round(delta))
    if won:
        delta = max(delta, 8)
    else:
        delta = min(delta, -8)
    st["elo"] = int(max(0, me + delta))
    st["played"] = st.get("played", 0) + 1
    st["wins"] = st.get("wins", 0) + (1 if won else 0)
    st["best"] = max(st.get("best", 0), st["elo"]) if st["played"] >= ELO_CALIBRATION else st.get("best", 0)
    msgs = []
    if st["played"] == ELO_CALIBRATION:
        msgs.append(f"Рейтинг Премьера открыт: {st['elo']}")
    elif st["played"] > ELO_CALIBRATION:
        msgs.append(f"Рейтинг Премьера: {st['elo']} ({'+' if delta >= 0 else ''}{delta})")
    return st, msgs, delta


def new_elo_state():
    return {"elo": ELO_START, "played": 0, "wins": 0, "best": 0}


# ── События хаоса (только «Обычный») ─────────────────────────────────────────
CHAOS = {"first": 25.0, "every": (28.0, 40.0)}
CHAOS_EVENTS = {
    "feather_rain": {"name": "ПЕРЬЕПАД!", "sub": "С неба сыплются перья — собирайте", "color": "#fbbf24"},
    "med_rain":     {"name": "АПТЕЧНЫЙ ДОЖДЬ", "sub": "Аптечки по всей карте", "color": "#4ade80"},
    "tailwind":     {"name": "ПОПУТНЫЙ ВЕТЕР", "sub": "Все быстрее на 8 секунд", "color": "#22d3ee"},
    "frenzy":       {"name": "БЕЗУМИЕ", "sub": "Перезарядка сброшена, ярость у всех", "color": "#f43f5e"},
    "meteors":      {"name": "МЕТЕОРИТЫ!", "sub": "Смотрите на красные круги", "color": "#fb923c"},
}

TEAM_NAMES = {"A": "Сизари", "B": "Каркуны"}
TEAM_COLORS = {"A": UI["ally"], "B": UI["enemy"]}

DIFF_ORDER = ["easy", "normal", "hard"]

DIFFICULTIES = {
    "easy": {
        "name": "Лёгкая", "color": "#4ade80",
        "bot_hp": 0.80, "bot_dmg": 0.70, "reaction": 0.55, "aim_error": 14.0,
        "aggression": 0.45, "ability_chance": 0.35, "heal_at": 0.30, "retreat_at": 0.20,
        "level_offset": (-4, 0), "star_offset": (-1, 0), "reward": 0.8,
    },
    "normal": {
        "name": "Норма", "color": "#fbbf24",
        "bot_hp": 1.00, "bot_dmg": 1.00, "reaction": 0.32, "aim_error": 7.0,
        "aggression": 0.65, "ability_chance": 0.6, "heal_at": 0.40, "retreat_at": 0.25,
        "level_offset": (-2, 2), "star_offset": (-1, 1), "reward": 1.0,
    },
    "hard": {
        "name": "Хардкор", "color": "#f43f5e",
        "bot_hp": 1.20, "bot_dmg": 1.25, "reaction": 0.16, "aim_error": 3.0,
        "aggression": 0.85, "ability_chance": 0.9, "heal_at": 0.50, "retreat_at": 0.30,
        "level_offset": (0, 4), "star_offset": (0, 1), "reward": 1.5,
    },
}


# ═══════════════════════════════════════════════════════════════════════════
#  ЗОНА
# ═══════════════════════════════════════════════════════════════════════════

ZONE = {
    "dps": 200.0,            # красная зона: 200 урона в секунду
    "edge_warn": 8.0,        # метров до края — предупреждение
    "color": UI["zone"],
    # фазы баттл-рояля: (ожидание, сужение, доля от радиуса карты)
    "phases_br": [(25.0, 25.0, 0.72), (18.0, 22.0, 0.48), (14.0, 18.0, 0.28),
                  (10.0, 15.0, 0.12), (8.0, 14.0, 0.0)],
    # раунд соревновательного режима: после round_time — схлопывание
    "phases_round": [(0.0, 22.0, 0.0)],
    "final_phase_from": 3,   # индекс фазы, с которой — «финальная зона» (климакс музыки)
}

ZONE_WARN_EDGE = "⚠️ Осторожно! Вы на краю безопасной зоны — отлетите к центру"
ZONE_WARN_IN = "🔥 ВЫ ГОРИТЕ! Улетайте из красной зоны к центру!"
SUDDEN_DEATH_TEXT = "☠️ ВНЕЗАПНАЯ СМЕРТЬ! Зона схлопывается"


# ═══════════════════════════════════════════════════════════════════════════
#  НАШЕСТВИЕ (волны)
# ═══════════════════════════════════════════════════════════════════════════

WAVES = {
    "boss_every": 5,
    "base_count": 3,
    "count_per_wave": 1.5,
    "max_enemies": 14,
    "pause": 6.0,                # пауза между волнами
    "heal_between": 0.25,        # лечение между волнами
    "hp_scale": 0.06,            # +6% HP врагов за волну
    "dmg_scale": 0.04,           # +4% урона врагов за волну
    "boss_hp": 5.0,
    "boss_dmg": 1.6,
    "boss_size": 1.8,
    "boss_pool": ["eagle", "penguin", "goose", "vulture", "peacock", "hawk"],
    "phoenix_boss_from": 20,     # с 20-й волны босс может быть Жар-Птицей
}


def wave_composition(wave, rng=None):
    """Состав волны: список dict(bird, level, stars, boss, hp_mul, dmg_mul, size_mul)."""
    rng = rng or random
    wave = max(1, int(wave))
    is_boss = wave % WAVES["boss_every"] == 0
    count = min(WAVES["max_enemies"], WAVES["base_count"] + int(wave * WAVES["count_per_wave"]))
    max_rar = clamp(1 + wave // 3, 1, 5)
    stars = clamp(1 + (wave - 1) // 4, 1, MAX_STARS)
    level = clamp(1 + (wave - 1) * 2, 1, level_cap(stars))
    hp_mul = 1 + WAVES["hp_scale"] * (wave - 1)
    dmg_mul = 1 + WAVES["dmg_scale"] * (wave - 1)
    pool = [b["id"] for b in BIRDS if b["wG"] <= max_rar and b["id"] != "phoenix"]
    out = []
    if is_boss:
        count = max(2, count // 2)
        bpool = list(WAVES["boss_pool"])
        if wave >= WAVES["phoenix_boss_from"]:
            bpool.append("phoenix")
        boss_bird = rng.choice(bpool)
        boss_stars = clamp(stars + 1, 1, MAX_STARS)
        out.append({
            "bird": boss_bird, "level": clamp(level + 3, 1, level_cap(boss_stars)),
            "stars": boss_stars, "boss": True,
            "hp_mul": hp_mul * (WAVES["boss_hp"] + wave * 0.15),
            "dmg_mul": dmg_mul * WAVES["boss_dmg"], "size_mul": WAVES["boss_size"],
        })
    for _ in range(count):
        out.append({
            "bird": rng.choice(pool), "level": clamp(level + rng.randint(-1, 1), 1, level_cap(stars)),
            "stars": stars, "boss": False, "hp_mul": hp_mul, "dmg_mul": dmg_mul, "size_mul": 1.0,
        })
    return out


# ═══════════════════════════════════════════════════════════════════════════
#  БОТЫ: подбор птицы и имена
# ═══════════════════════════════════════════════════════════════════════════

BOT_NAMES = [
    "Курлык228", "БатонВор", "Петрович_ЖЭК", "Управдом", "СемкиНаЛавке", "Карниз_Кинг",
    "Сизарь_Олд", "Двор_Зверь", "Шаурма_Лорд", "Пух_и_Перо", "Ворчун_с_5го", "Тётя_Валя",
    "Гараж_Босс", "Капремонт", "Счётчик_Воды", "Квитанция", "Домофон", "ЛифтНеРаботает",
    "Бабка_у_подъезда", "Клювастый", "Ночной_Сторож", "Птенчик2009", "Крышуемый",
    "Голубь_Мира", "ПернатыйБык", "Ржавый_Карниз", "Перфоратор", "Хрущёвка",
    "Сантехник_Гена", "Мусоропровод", "Плановое_Отключение", "Газовщик", "ДядяВитя",
    "Шлагбаум", "Сосед_Сверху", "Коврик_у_Двери", "Пятый_Подъезд", "Председатель_ТСЖ",
    "КрошкаБатон", "Гопник_Пернатый", "Лавочка", "Труба_ТЭЦ", "Магистраль_77",
]


def bot_loadout(player_level, player_stars, difficulty="normal", rng=None, exclude=()):
    """Подобрать птицу, уровень и звёзды бота относительно игрока."""
    rng = rng or random
    d = DIFFICULTIES[difficulty]
    stars = clamp(player_stars + rng.randint(*d["star_offset"]), 1, MAX_STARS)
    pool = [b for b in BIRDS if b["id"] not in exclude]
    if not pool:
        pool = list(BIRDS)
    if player_stars < 5:
        pool = [b for b in pool if b["id"] != "phoenix"] or pool
    weights = [max(0.4, 7 - b["wG"]) for b in pool]
    bird = rng.choices(pool, weights=weights, k=1)[0]["id"]
    if bird == "phoenix":
        stars = MAX_STARS
    level = clamp(player_level + rng.randint(*d["level_offset"]), 1, level_cap(stars))
    return {"bird": bird, "level": level, "stars": stars}


def bot_names(n, rng=None):
    rng = rng or random
    names = list(BOT_NAMES)
    rng.shuffle(names)
    out = []
    for i in range(n):
        out.append(names[i % len(names)] + ("" if i < len(names) else str(i)))
    return out


# ═══════════════════════════════════════════════════════════════════════════
#  ЛЁТНАЯ ФИЗИКА И УПРАВЛЕНИЕ
# ═══════════════════════════════════════════════════════════════════════════

FLIGHT = {
    "gravity": 22.0,
    "stall_speed": 6.0,          # ниже этой горизонтальной скорости — сваливание
    "stall_gravity_mul": 1.6,    # ускорение падения при сваливании
    "lift": 1.0,
    "accel": 14.0,
    "drag": 1.6,
    "turn_rate": 160.0,          # град/с при управлении мышью/клавишами
    "pitch_limit": 70.0,
    "climb_rate": 9.0,           # SPACE — набор высоты
    "descend_rate": 12.0,        # CTRL — снижение
    "min_cruise": 0.55,          # доля от скорости, которую птица держит без W
    "ground_speed_mul": 0.62,    # бег по земле
    "ground_jump": 9.0,
    "landing_speed": 4.0,
    "takeoff_speed": 7.0,
    "perch_snap": 1.2,           # дистанция «прилипания» к проводам/крышам
    "dive_pitch_fold": -25.0,    # тангаж, с которого крылья складываются
}

STAMINA = {
    "max": 100.0,
    "drain": 30.0,               # в секунду при спринте
    "regen": 20.0,
    "regen_delay": 0.8,
    "sprint_mul": 1.45,
    "min_to_sprint": 12.0,
}

COMBAT = {
    "hitstop_kill": 0.08,
    "hitstop_hit": 0.025,
    "shake_hit": 0.18,
    "shake_kill": 0.45,
    "final_slowmo": 0.3,          # timescale на финальном убийстве
    "final_slowmo_time": 1.4,
    "iframes_on_spawn": 2.0,
    "knock_decay": 4.0,
    "melee_height": 1.6,          # допуск по высоте ближних атак
    "dmg_number_life": 0.9,
    "killfeed_size": 5,
    "killfeed_time": 5.0,
    "low_hp": 0.25,               # порог «низкое HP» — сердцебиение и климакс
    "spectate_key": "space",
}

CONTROLS = [
    ("W A S D", "Полёт / бег"),
    ("Мышь", "Обзор и прицел"),
    ("SHIFT", "Спринт (тратит стамину)"),
    ("ПРОБЕЛ", "Набор высоты / прыжок / следующий союзник"),
    ("CTRL", "Снижение / посадка"),
    ("ЛКМ ПКМ Q E R F", "Способности (открываются на ★1–★6)"),
    ("C", "Навык класса"),
    ("TAB", "Таблица игроков"),
    ("P / ESC", "Пауза"),
]


# ═══════════════════════════════════════════════════════════════════════════
#  НАГРАДЫ ЗА БОЙ
# ═══════════════════════════════════════════════════════════════════════════

def battle_rewards(mode, difficulty, place, total, kills, damage, won,
                   wave=0, picked_feathers=0, mods=None, rounds_won=0, capture_pct=0.0, hyper=False):
    """
    Награды за бой. mods — модификаторы птицы игрока (bird_mods).
    rounds_won — выигранные раунды (соревновательные), capture_pct — доля удержания точек (Хот-Спот).
    Возвращает dict: feathers, xp (личный опыт птицы), sp, breakdown (список строк).
    """
    mods = mods or MOD_DEFAULTS
    md = MODES[mode]
    rm = DIFFICULTIES[difficulty]["reward"]
    bd = []

    f = md["reward_base"]
    bd.append(("Участие", md["reward_base"]))
    kf = kills * 12
    if kf:
        bd.append((f"Сбито: {kills}", kf))
    df = int(damage * 0.05)
    if df:
        bd.append(("Урон", df))
    f += kf + df
    if mode in ("br", "carpet") and total > 1:
        pf = int(round((total - place) / (total - 1) * 60))
        if pf:
            bd.append((f"Место {place}/{total}", pf))
        f += pf
    if mode == "waves":
        wf = wave * 14
        if wf:
            bd.append((f"Волн: {wave}", wf))
        f += wf
    if rounds_won:
        rf = rounds_won * 8
        bd.append((f"Раундов: {rounds_won}", rf))
        f += rf
    if capture_pct > 0:
        cf = int(round(capture_pct * 50))
        if cf:
            bd.append((f"Удержание {int(round(capture_pct * 100))}%", cf))
        f += cf
    if won and md["win_bonus"]:
        bd.append(("Победа", md["win_bonus"]))
        f += md["win_bonus"]
    if picked_feathers:
        bd.append(("Подобрано", picked_feathers))
        f += picked_feathers

    if hyper:
        hb = int(round(f * HYPER["feather_bonus"]))
        if hb:
            bd.append((f"{HYPER['name']} +{int(HYPER['feather_bonus'] * 100)}%", hb))
        f += hb
    feathers = int(round(f * rm * mods["feather_mul"]))
    xp = 20 + kills * 8 + damage * 0.08 + (25 if won else 0) + wave * 10 + rounds_won * 6
    if mode in ("br", "carpet") and total > 1:
        xp += (total - place) * 2
    xp = int(round(xp * rm * mods["xp_mul"]))
    sp = 10 + kills * 4 + (20 if won else 0) + wave * 5
    sp = int(round(sp * rm))
    return {"feathers": feathers, "xp": xp, "sp": sp, "breakdown": bd}


# ═══════════════════════════════════════════════════════════════════════════
#  СТАРТ, МЕНЮ, НОВОСТИ, СОВЕТЫ, АДМИНКА, КАЧЕСТВО
# ═══════════════════════════════════════════════════════════════════════════

STARTING_BIRDS = ["pigeon"]
STARTING_FEATHERS = 300
STARTING_SP = 0
STARTING_ITEMS = {"feather_silver": 0}

# ── список изменений: раскрывающаяся панель «Новости» в меню ──────────────
CHANGELOG = [
    {"ver": "v3.10", "title": "Оптимизация, анимации и честный бой", "items": [
        "Большая оптимизация: исправлены утечки звука и интерфейса, частицы рисуются одним пакетом — "
        "бой и меню больше не проседают при атаках и полёте.",
        "Настройка «Масштаб рендера 3D»: на слабых видеокартах ставьте 50–70% — интерфейс остаётся чётким.",
        "Птицы с длинной шеей тянут её вперёд в полёте и при ударе, в покое держат изящную S-образную шею.",
        "У каждой птицы свой стиль: Жар-Птица парит величаво со шлейфом огня, колибри зависает, "
        "чайка планирует, пингвин ковыляет, дятел долбит.",
        "Починены «сломанные» клювы с лишней пирамидой у многих птиц.",
        "Каждая птица получила новый скин — от «Почтового» голубя до «Тени» Жар-Птицы.",
        "Птиц можно купить в ангаре: за свободный опыт (1 000 × редкость) или за перья (1 000 × баллы контента: "
        "скины, анимации, развитие). Яйца по-прежнему работают.",
        "Новый под-режим «Обычный 5×5»: командный бой попроще и с хаос-модом.",
        "В «Тренировке» теперь все режимы и все карты.",
        "Соревновательный и Премьер идут только на «Миражске» и новой карте «Порт Сизый» — они выверены под рейтинг.",
        "Каньон для Каркуш: оазис больше не висит в воздухе — он лежит на дне каньона.",
        "Способности больше не проносят сквозь стены и не застревают в текстурах.",
        "Боевая музыка: новые жанры, и два последних трека не повторяются в следующем бою.",
        "Вылупление: чем реже птица, тем мощнее вспышка, частицы и музыкальная тема.",
        "Новый логотип собственным шрифтом, раскрывающиеся новости, Мутаген подешевел до 1 000 перьев.",
        "Убран фейковый поиск матча: «В БОЙ» сразу начинает бой.",
    ]},
    {"ver": "v3.9", "title": "Новый экран «Играть», звания и Премьер", "items": [
        "Новый экран «Играть»: Обычный, Соревновательный и Тренировка, выбор нескольких карт.",
        "Соревновательный, Напарники, Дуэль и Премьер — звания и Эло со статусом Hyper Bird.",
        "План «Ковёр»: полёты запрещены. Пингвины и киви наконец-то в своей стихии.",
        "План «Хот-Спот»: удержание точек на новых картах Водокачка, Переправа и Теплотрасса.",
        "Окно больше не выпадает из полноэкранного режима, а интерфейс подстраивается под размер.",
        "Тонкие настройки графики, установщик и заметно больше FPS.",
        "Живая ферма на фоне магазина.",
    ]},
    {"ver": "v3.8", "title": "Маги и эволюция", "items": [
        "Маги прилетели! Какаду и Сыч осваивают звуковую и лунную магию.",
        "Жар-Птица перешла в класс Магов и получила скин «Холод».",
        "Эволюция через Мутаген больше не сбрасывает звёзды и уровни.",
        "Наземные птицы после эволюции летают — и в ангаре, и в бою.",
        "Новая арена «Миражск» — только для командных боёв 5×5.",
        "Красная зона стала злее: 200 урона в секунду. Не зевайте.",
    ]},
    {"ver": "v3.7", "title": "Провода и гарант", "items": [
        "На проводах ЛЭП над Озером Туманов можно сидеть. Током не бьёт — проверено голубями.",
        "Общие пити-счётчики яиц: ★4 через 50, ★5 через 150, ★6 через 300 открытий.",
    ]},
]

# плоский список (версия, текст) — для краткой ленты в меню
NEWS = [(c["ver"], t) for c in CHANGELOG for t in c["items"]]

LOADING_TIPS = [
    "Птица без горизонтальной скорости сваливается. Не зависайте — машите!",
    "SHIFT — спринт. Стамина восстанавливается, если немного передохнуть.",
    "Красная зона наносит 200 урона в секунду. Это не баг, это ЖКХ.",
    "Ящики, бочки и телевизоры ломаются клювом и дают перья и аптечки.",
    "Танк держит C — блок режет 65% урона, но сильно замедляет.",
    "Маг метит врагов Аркан-сдвигом: по меченым +25% урона.",
    "Яд трясёт камеру и снижает подъёмную силу — держитесь выше.",
    "Мороз замедляет на 40%. Колибри об этом знает и пользуется.",
    "В командных режимах после гибели жмите ПРОБЕЛ — следующий союзник.",
    "Хот-Спот: стойте в круге точки — без врагов рядом она перекрашивается в ваш цвет.",
    "План «Ковёр»: прыжок — ПРОБЕЛ. Летать нельзя никому, даже орлу.",
    "Hyper Bird открывает рейтинговые режимы и даёт +10% перьев за каждый бой.",
    "В Премьере рейтинг Эло растёт быстрее, если выигрывать с большим отрывом по раундам.",
    "Звезда открывает новый слот способности: ★1 ЛКМ … ★6 F.",
    "Перья-предметы для звёзд продаются в магазине.",
    "Эволюция требует 50 ур., ★6 и Мутаген. Звёзды не сбрасываются.",
    "Каждые 5 волн в Нашествии прилетает босс. Запаситесь аптечками.",
    "На проводах ЛЭП можно сесть и отдышаться.",
    "Боты не нападают вдвоём на одного. Обычно.",
]

# Админ-панель: секретный пункт в настройках + пароль.
#  Сам пароль в коде не хранится — только соль и PBKDF2-HMAC-SHA256 от него.
ADMIN_KDF = {
    "salt": "57bb57d264114c2d1d71c85229173240",
    "iter": 120000,
    "hash": "c6d09d753d466c1d2ca830477266cd32b0703cd9406b8a513132945f4e4109e1",
}
ADMIN_MAX_TRIES = 3          # ошибок подряд до блокировки
ADMIN_LOCKOUT = 30.0         # секунд блокировки
ADMIN_SECRET_CLICKS = 5      # кликов по номеру сборки в настройках, чтобы появился пункт

# если пароль набран в русской раскладке — переводим в латиницу по клавишам
_RU_KEYS = "йцукенгшщзхъфывапролджэячсмитьбю.ЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБЮ,ё"
_EN_KEYS = "qwertyuiop[]asdfghjkl;'zxcvbnm,./QWERTYUIOP{}ASDFGHJKL:\"ZXCVBNM<>?`"
_RU2EN = {ord(r): e for r, e in zip(_RU_KEYS, _EN_KEYS)}


def check_admin_password(text):
    import hashlib
    import hmac
    raw = str(text or "")
    cands = [raw, raw.translate(_RU2EN)]
    salt = bytes.fromhex(ADMIN_KDF["salt"])
    want = bytes.fromhex(ADMIN_KDF["hash"])
    for c in dict.fromkeys(cands):
        got = hashlib.pbkdf2_hmac("sha256", c.strip().encode("utf-8"), salt, ADMIN_KDF["iter"])
        if hmac.compare_digest(got, want):
            return True
    return False

QUALITY_ORDER = ["low", "medium", "high"]

# Тонкие настройки графики: ключ → (мин, макс, подпись, формат/варианты, применяется)
#   live    — сразу, в т.ч. в бою
#   battle  — со следующего боя
#   restart — после перезапуска игры
GFX_LIMITS = {
    "gfx_render_scale": (0.5, 1.0, "Масштаб рендера 3D", "%", "live"),
    "gfx_view_dist":  (120.0, 420.0, "Дальность прорисовки", "м", "live"),
    "gfx_particles":  (0.0, 1.0, "Частицы и эффекты", "%", "live"),
    "gfx_decor":      (0.3, 1.0, "Детализация мира", "%", "battle"),
    "gfx_fog":        (0.5, 1.6, "Плотность тумана", "x", "live"),
    "gfx_bird_lod":   (30.0, 160.0, "Анимация дальних птиц", "м", "live"),
    "gfx_plates":     (25.0, 120.0, "Таблички с именами", "м", "live"),
    "gfx_ambient":    (0, 1, "Атмосфера (пыль, светлячки, снег)", "bool", "live"),
    "gfx_bird_fx":    (0, 1, "Свечение и частицы скинов", "bool", "battle"),
    "gfx_wind":       (0, 1, "Линии скорости", "bool", "live"),
    "gfx_dmg_numbers": (0, 1, "Цифры урона", "bool", "live"),
    "gfx_msaa":       (0, 8, "Сглаживание MSAA", "choice", "restart"),
}
GFX_ORDER = ["gfx_render_scale", "gfx_view_dist", "gfx_particles", "gfx_decor", "gfx_fog", "gfx_bird_lod", "gfx_plates",
             "gfx_ambient", "gfx_bird_fx", "gfx_wind", "gfx_dmg_numbers", "gfx_msaa"]
MSAA_OPTIONS = [(0, "Выкл"), (2, "2x"), (4, "4x"), (8, "8x")]
FPS_LIMIT_OPTIONS = [(0, "Нет"), (30, "30"), (60, "60"), (120, "120"), (144, "144"), (240, "240")]
WINDOW_MODE_OPTIONS = [("windowed", "Оконный"), ("borderless", "Без рамки"), ("fullscreen", "Полный экран")]

QUALITY_PRESETS = {
    "low":    {"name": "Низкие", "gfx": {
        "gfx_render_scale": 0.7, "gfx_view_dist": 160.0, "gfx_particles": 0.35, "gfx_decor": 0.5, "gfx_fog": 1.3, "gfx_bird_lod": 40.0,
        "gfx_plates": 50.0, "gfx_ambient": False, "gfx_bird_fx": False, "gfx_wind": True,
        "gfx_dmg_numbers": True, "gfx_msaa": 0}},
    "medium": {"name": "Средние", "gfx": {
        "gfx_render_scale": 1.0, "gfx_view_dist": 260.0, "gfx_particles": 0.7, "gfx_decor": 0.8, "gfx_fog": 1.0, "gfx_bird_lod": 70.0,
        "gfx_plates": 75.0, "gfx_ambient": True, "gfx_bird_fx": True, "gfx_wind": True,
        "gfx_dmg_numbers": True, "gfx_msaa": 0}},
    "high":   {"name": "Высокие", "gfx": {
        "gfx_render_scale": 1.0, "gfx_view_dist": 380.0, "gfx_particles": 1.0, "gfx_decor": 1.0, "gfx_fog": 0.85, "gfx_bird_lod": 120.0,
        "gfx_plates": 100.0, "gfx_ambient": True, "gfx_bird_fx": True, "gfx_wind": True,
        "gfx_dmg_numbers": True, "gfx_msaa": 4}},
}
QUALITY_NAMES = {"low": "Низкие", "medium": "Средние", "high": "Высокие", "custom": "Своя"}


def graphics(settings):
    """Итоговые параметры графики из настроек (пресет + ручные правки)."""
    q = settings.get("quality", "medium") if settings else "medium"
    base = dict(QUALITY_PRESETS.get(q if q in QUALITY_PRESETS else "medium")["gfx"])
    if settings:
        for k in GFX_ORDER:
            if k in settings and settings[k] is not None:
                base[k] = settings[k]
    return {
        "render_scale": float(base.get("gfx_render_scale", 1.0)),
        "particles": float(base["gfx_particles"]),
        "decor": float(base["gfx_decor"]),
        "view_dist": float(base["gfx_view_dist"]),
        "fog_mul": float(base["gfx_fog"]),
        "bots_lod": float(base["gfx_bird_lod"]),
        "plate_dist": float(base["gfx_plates"]),
        "ambient": bool(base["gfx_ambient"]),
        "bird_fx": bool(base["gfx_bird_fx"]),
        "wind": bool(base["gfx_wind"]),
        "dmg_numbers": bool(base["gfx_dmg_numbers"]),
        "msaa": int(base["gfx_msaa"]),
    }


def preset_matches(settings, q):
    pr = QUALITY_PRESETS.get(q)
    if not pr:
        return False
    for k, v in pr["gfx"].items():
        cur = settings.get(k, v)
        if isinstance(v, bool):
            if bool(cur) != v:
                return False
        elif abs(float(cur) - float(v)) > 1e-3 * max(1.0, abs(float(v))):
            return False
    return True


SORT_OPTIONS = [
    ("rarity", "Редкость"),
    ("power", "Сила"),
    ("level", "Уровень"),
    ("name", "Имя"),
]

FILTER_OPTIONS = [("all", "Все")] + [(c, CLASSES[c]["name"]) for c in CLASS_ORDER]


# ═══════════════════════════════════════════════════════════════════════════
#  САМОПРОВЕРКА ДАННЫХ
# ═══════════════════════════════════════════════════════════════════════════

def validate():
    """Проверить целостность данных. Возвращает список ошибок (пустой — всё ок)."""
    errors = []
    req_fields = ["id", "em", "name", "sp", "cls", "wG", "hp", "dmg", "spd", "size", "col",
                  "lore", "abs", "abil", "passive", "ground", "dot", "can_evolve",
                  "evo_text", "tag", "shape"]
    seen_sets = {}
    for b in BIRDS:
        for f in req_fields:
            if f not in b:
                errors.append(f"{b.get('id')}: нет поля {f}")
        if b["cls"] not in CLASSES:
            errors.append(f"{b['id']}: неизвестный класс {b['cls']}")
        if len(b["abil"]) != 6:
            errors.append(f"{b['id']}: abil должно быть 6")
        for t in b["abil"]:
            if t not in ABILITIES:
                errors.append(f"{b['id']}: неизвестная способность {t}")
        if b["abil"][0] != "peck" or b["abil"][1] != "dash":
            errors.append(f"{b['id']}: слоты ЛКМ/ПКМ должны быть peck/dash")
        if not is_hyper(b["abil"][5]):
            errors.append(f"{b['id']}: слот F должен быть ГИПЕР")
        key = tuple(b["abil"])
        if key in seen_sets:
            errors.append(f"{b['id']}: набор способностей совпадает с {seen_sets[key]}")
        seen_sets[key] = b["id"]
        if set(b["abs"]) != set(SLOT_KEYS):
            errors.append(f"{b['id']}: abs должен иметь ключи {SLOT_KEYS}")
        for c in ("body", "belly", "wing", "beak", "accent"):
            if c not in b["col"]:
                errors.append(f"{b['id']}: нет цвета {c}")
        if b["dot"] is not None and b["dot"] not in ELEMENTS:
            errors.append(f"{b['id']}: неизвестная стихия {b['dot']}")
        needs_el = any(ABILITIES[t].get("element_required") for t in b["abil"])
        if needs_el and b["dot"] is None:
            errors.append(f"{b['id']}: стихийные способности, но dot не задан")
        if b["can_evolve"] and not (b.get("evo") and b["evo_text"]):
            errors.append(f"{b['id']}: эволюция без данных")
        if b["ground"] and b["can_evolve"] and not b["evo"]["mods"].get("flight"):
            errors.append(f"{b['id']}: наземная эволюция должна давать полёт")
        for k in b["passive"].get("mods", {}):
            if k not in MOD_DEFAULTS:
                errors.append(f"{b['id']}: неизвестный модификатор {k}")
        if b.get("evo"):
            for k in b["evo"]["mods"]:
                if k not in MOD_DEFAULTS:
                    errors.append(f"{b['id']}: неизвестный модификатор эволюции {k}")
    if len(BIRDS) != 22:
        errors.append(f"птиц {len(BIRDS)}, ожидалось 22")
    if len(BIRD_BY_ID) != len(BIRDS):
        errors.append("повторяющиеся id птиц")
    if set(ABILITY_ORDER) != set(ABILITIES):
        errors.append("ABILITY_ORDER не совпадает с ABILITIES")
    if sorted(EVOLVABLE) != sorted(["pigeon", "crow", "penguin", "kiwi", "seagull",
                                    "rooster", "swan", "goose"]):
        errors.append(f"список эволюций неверен: {EVOLVABLE}")
    for e, egg in EGGS.items():
        if min(egg["weights"]) < egg["min_rarity"]:
            errors.append(f"яйцо {e}: веса ниже гаранта")
    for r in range(1, 7):
        if not birds_by_rarity(r):
            errors.append(f"нет птиц редкости {r}")
    for mid, m in MAPS.items():
        for md in m["modes"]:
            if md not in MODES:
                errors.append(f"карта {mid}: неизвестный режим {md}")
    for md in MODES:
        if not maps_for_mode(md):
            errors.append(f"режим {md}: нет карт")
    for mid in maps_for_mode("hotspot"):
        pts = MAPS[mid]["gen"].get("points", [])
        if len(pts) != MAPS[mid].get("points"):
            errors.append(f"карта {mid}: число точек не совпадает")
    for c in MODE_CATEGORIES:
        for md in c["modes"]:
            if MODES[md]["cat"] != c["id"]:
                errors.append(f"режим {md}: категория не совпадает")
    for k, (lo, hi, *_rest) in GFX_LIMITS.items():
        for q in QUALITY_ORDER:
            v = QUALITY_PRESETS[q]["gfx"].get(k)
            if v is not None and not (lo <= v <= hi):
                errors.append(f"пресет {q}: {k}={v} вне [{lo}, {hi}]")
    return errors


if __name__ == "__main__":
    errs = validate()
    print(f"{GAME_TITLE} {VERSION_FULL} — data.py")
    print(f"Классов: {len(CLASSES)}, птиц: {len(BIRDS)}, способностей: {len(ABILITIES)}, "
          f"карт: {len(MAPS)}, режимов: {len(MODES)}, яиц: {len(EGGS)}, предметов: {len(ITEMS)}")
    for b in BIRDS:
        s1 = compute_stats(b["id"], 1, start_stars(b["id"]))
        s50 = compute_stats(b["id"], 50, 6, b["can_evolve"])
        print(f"  {b['id']:<12} {CLASSES[b['cls']]['name']:<8} ★{b['wG']}  "
              f"1ур: {s1['hp']:>4}/{s1['dmg']:>5}/{s1['spd']:>5}  "
              f"50ур★6: {s50['hp']:>4}/{s50['dmg']:>6}/{s50['spd']:>5}  сила {s50['power']}")
    print("Ошибки:" if errs else "Проверка: OK")
    for e in errs:
        print("  ✗", e)
