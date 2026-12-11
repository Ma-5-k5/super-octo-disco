# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.10 — save.py
Сохранение и загрузка прогресса (save.json рядом с игрой), миграции старых
форматов, настройки, все операции с прогрессом: покупки, яйца, прокачка,
эволюция, награды за бой, звания и Эло, Hyper Bird, админ-выдачи. Без Ursina.
"""

import copy
import json
import os
import random
import shutil
import time

import data as D

GAME_DIR = os.path.dirname(os.path.abspath(__file__))
SAVE_FILE = os.path.join(GAME_DIR, "save.json")
AUTOSAVE_INTERVAL = 20.0

DEFAULT_SETTINGS = {
    "master": 0.8,          # общая громкость 0..1
    "music": 0.6,           # музыка 0..1
    "sfx": 0.8,             # звуки 0..1
    "sensitivity": 1.0,     # чувствительность мыши 0.2..3
    "quality": "medium",    # low / medium / high / custom (пресет графики)
    "hitboxes": False,      # показывать хитбоксы
    "show_fps": False,      # счётчик FPS
    "invert_y": False,      # инверсия мыши по вертикали
    "camera_shake": 1.0,    # сила тряски камеры 0..1
    "window_mode": "windowed",   # windowed / borderless / fullscreen
    "window_size": None,         # [w, h] оконного режима (запоминается)
    "gfx_vsync": True,           # вертикальная синхронизация (после перезапуска)
    "gfx_fps_limit": 0,          # ограничение FPS, 0 — нет
}
DEFAULT_SETTINGS.update(D.QUALITY_PRESETS["medium"]["gfx"])

SETTING_LIMITS = {
    "master": (0.0, 1.0), "music": (0.0, 1.0), "sfx": (0.0, 1.0),
    "sensitivity": (0.2, 3.0), "camera_shake": (0.0, 1.0),
}
for _k, (_lo, _hi, _lbl, _fmt, _when) in D.GFX_LIMITS.items():
    if _fmt not in ("bool", "choice"):
        SETTING_LIMITS[_k] = (float(_lo), float(_hi))
BOOL_SETTINGS = ("hitboxes", "show_fps", "invert_y", "gfx_vsync") + tuple(
    k for k, v in D.GFX_LIMITS.items() if v[3] == "bool")
RANKED_MODES = [m for m in D.MODE_ORDER if D.MODES[m].get("ranked") == "rank"]


def default_bird_state(bird_id):
    return {
        "level": 1,
        "xp": 0,
        "stars": D.start_stars(bird_id),
        "evolved": False,
        "skin": 0,
        "battles": 0,
        "wins": 0,
        "kills": 0,
        "obtained": time.time(),
    }


def default_stats():
    return {
        "battles": 0, "wins": 0, "kills": 0, "deaths": 0, "damage": 0,
        "mutagens": 0, "best_wave": 0, "eggs": 0, "bought": 0, "playtime": 0.0,
        "evolutions": 0, "top3": 0,
    }


def default_save():
    birds = {bid: default_bird_state(bid) for bid in D.STARTING_BIRDS}
    items = {iid: 0 for iid in D.ITEMS}
    for k, v in D.STARTING_ITEMS.items():
        items[k] = v
    return {
        "version": D.SAVE_VERSION,
        "created": time.time(),
        "saved": time.time(),
        "feathers": D.STARTING_FEATHERS,
        "sp": D.STARTING_SP,
        "items": items,
        "birds": birds,
        "selected": D.STARTING_BIRDS[0],
        "pity": D.new_pity(),
        "stats": default_stats(),
        "last": default_last(),
        "settings": dict(DEFAULT_SETTINGS),
        "seen_version": "",
        "hyper_until": 0.0,
        "ranks": {m: D.new_rank_state() for m in RANKED_MODES},
        "premier": D.new_elo_state(),
    }


def default_last():
    return {"cat": "casual", "mode": "br", "map": "city", "difficulty": "normal", "battle_track": -1,
            "maps": {m: list(D.maps_for_mode(m)) for m in D.MODE_ORDER}, "maps_v": 310}


# ═══════════════════════════════════════════════════════════════════════════
#  МИГРАЦИИ
#  v1: {"coins", "owned": [ids], "levels": {id: lvl}, "selected"}
#  v2: birds: {id: {"level", "xp", "stars"}}, "feathers", "mutagens": int
#  v3: как v2 + "pity": int (один счётчик), без skin/evolved
#  v4: + skin/evolved, пити по редкостям, settings.fullscreen, режим "team"
#  v5: текущая схема — категории режимов, звания, Эло, Hyper Bird, режим окна,
#      тонкие настройки графики
# ═══════════════════════════════════════════════════════════════════════════

def _migrate_v1(s):
    out = default_save()
    out["feathers"] = int(s.get("coins", s.get("feathers", D.STARTING_FEATHERS)))
    owned = s.get("owned", D.STARTING_BIRDS)
    levels = s.get("levels", {})
    out["birds"] = {}
    for bid in owned:
        if bid in D.BIRD_BY_ID:
            st = default_bird_state(bid)
            st["level"] = int(levels.get(bid, 1))
            out["birds"][bid] = st
    out["selected"] = s.get("selected", D.STARTING_BIRDS[0])
    out["version"] = 2
    out["mutagens"] = 0
    return out


def _migrate_v2(s):
    s = dict(s)
    muts = int(s.pop("mutagens", 0))
    items = s.get("items", {})
    items["mutagen"] = int(items.get("mutagen", 0)) + muts
    s["items"] = items
    s["version"] = 3
    return s


def _migrate_v3(s):
    s = dict(s)
    p = s.get("pity", 0)
    if isinstance(p, (int, float)):
        p = int(p)
        s["pity"] = {str(t): min(p, D.PITY[t] - 1) for t in D.PITY}
    for bid, st in s.get("birds", {}).items():
        st.setdefault("evolved", False)
        st.setdefault("skin", 0)
    s["version"] = 4
    return s


def _migrate_v4(s):
    s = dict(s)
    st = dict(s.get("settings", {}))
    if st.pop("fullscreen", False):
        st["window_mode"] = "fullscreen"
    q = st.get("quality", "medium")
    if q in D.QUALITY_PRESETS:
        for k, v in D.QUALITY_PRESETS[q]["gfx"].items():
            st.setdefault(k, v)
    s["settings"] = st
    last = dict(s.get("last", {}))
    if last.get("mode") == "team":
        last["mode"] = "comp"
    if last.get("mode") in D.MODES:
        last["cat"] = D.mode_category(last["mode"])
    s["last"] = last
    s["version"] = 5
    return s


MIGRATIONS = {1: _migrate_v1, 2: _migrate_v2, 3: _migrate_v3, 4: _migrate_v4}


def migrate(s):
    """Довести сохранение любой старой версии до текущей."""
    if not isinstance(s, dict):
        return default_save()
    v = int(s.get("version", 1))
    guard = 0
    while v < D.SAVE_VERSION and guard < 10:
        fn = MIGRATIONS.get(v)
        if fn is None:
            break
        s = fn(s)
        v = int(s.get("version", v + 1))
        guard += 1
    s["version"] = D.SAVE_VERSION
    return sanitize(s)


def sanitize(s):
    """Заполнить недостающие поля, обрезать недопустимые значения."""
    base = default_save()
    for k, v in base.items():
        if k not in s:
            s[k] = copy.deepcopy(v)
    s["feathers"] = max(0, int(s.get("feathers", 0)))
    s["sp"] = max(0, int(s.get("sp", 0)))

    items = {iid: 0 for iid in D.ITEMS}
    for k, v in dict(s.get("items", {})).items():
        if k in items:
            items[k] = max(0, int(v))
    s["items"] = items

    birds = {}
    for bid, st in dict(s.get("birds", {})).items():
        if bid not in D.BIRD_BY_ID or not isinstance(st, dict):
            continue
        full = default_bird_state(bid)
        full.update(st)
        full["stars"] = int(D.clamp(int(full["stars"]), D.start_stars(bid), D.MAX_STARS))
        full["level"] = int(D.clamp(int(full["level"]), 1, D.level_cap(full["stars"])))
        full["xp"] = max(0, int(full["xp"]))
        full["evolved"] = bool(full["evolved"]) and D.BIRD_BY_ID[bid]["can_evolve"]
        nskins = len(D.bird_skins(bid))
        full["skin"] = int(D.clamp(int(full.get("skin", 0)), 0, nskins - 1))
        birds[bid] = full
    if not birds:
        birds = {bid: default_bird_state(bid) for bid in D.STARTING_BIRDS}
    s["birds"] = birds
    if s.get("selected") not in birds:
        s["selected"] = next(iter(birds))

    pity = D.new_pity()
    for t in D.PITY:
        pity[str(t)] = int(D.clamp(int(dict(s.get("pity", {})).get(str(t), 0)), 0, D.PITY[t] - 1))
    s["pity"] = pity

    stats = default_stats()
    stats.update({k: v for k, v in dict(s.get("stats", {})).items() if k in stats})
    s["stats"] = stats

    last = base["last"]
    src = dict(s.get("last", {}))
    maps_src = src.pop("maps", {}) if isinstance(src.get("maps"), dict) else {}
    src.pop("maps", None)
    last.update(src)
    if last["mode"] not in D.MODES:
        last["mode"] = "br"
    if last["cat"] not in D.CATEGORY_BY_ID or last["mode"] not in D.CATEGORY_BY_ID[last["cat"]]["modes"]:
        last["cat"] = D.mode_category(last["mode"])
    if last["map"] not in D.maps_for_mode(last["mode"]):
        last["map"] = D.maps_for_mode(last["mode"])[0]
    if last["difficulty"] not in D.DIFFICULTIES:
        last["difficulty"] = "normal"
    for m, lst in maps_src.items():
        if m in D.MODES and isinstance(lst, list):
            last["maps"][m] = [x for x in lst if x in D.maps_for_mode(m)]
    if int(last.get("maps_v", 0) or 0) < 310:
        # v3.10: соревновательные режимы — только на своих картах; новые карты сразу отмечены
        for m in ("casual5", "comp", "wingman", "duel", "premier", "waves"):
            last["maps"][m] = list(D.maps_for_mode(m))
        last["maps_v"] = 310
    s["last"] = last

    try:
        s["hyper_until"] = float(s.get("hyper_until", 0.0))
    except (TypeError, ValueError):
        s["hyper_until"] = 0.0
    ranks = {}
    for m in RANKED_MODES:
        st = D.new_rank_state()
        st.update({k: int(v) for k, v in dict(dict(s.get("ranks", {})).get(m, {})).items() if k in st})
        st["rank"] = int(D.clamp(st["rank"], 0, len(D.RANKS) - 1))
        st["rp"] = int(D.clamp(st["rp"], 0, 100))
        ranks[m] = st
    s["ranks"] = ranks
    pr = D.new_elo_state()
    pr.update({k: int(v) for k, v in dict(s.get("premier", {})).items() if k in pr})
    pr["elo"] = max(0, pr["elo"])
    s["premier"] = pr

    st = dict(DEFAULT_SETTINGS)
    st.update({k: v for k, v in dict(s.get("settings", {})).items() if k in DEFAULT_SETTINGS})
    for k, (lo, hi) in SETTING_LIMITS.items():
        try:
            st[k] = float(D.clamp(float(st[k]), lo, hi))
        except (TypeError, ValueError):
            st[k] = DEFAULT_SETTINGS[k]
    if st["quality"] not in D.QUALITY_PRESETS and st["quality"] != "custom":
        st["quality"] = "medium"
    if st["quality"] in D.QUALITY_PRESETS:
        # пресет — источник истины (в новых версиях в него добавляются параметры)
        st.update(D.QUALITY_PRESETS[st["quality"]]["gfx"])
    for k in BOOL_SETTINGS:
        st[k] = bool(st[k])
    if st["window_mode"] not in [m for m, _ in D.WINDOW_MODE_OPTIONS]:
        st["window_mode"] = "windowed"
    ws = st.get("window_size")
    if not (isinstance(ws, (list, tuple)) and len(ws) == 2 and all(isinstance(v, (int, float)) for v in ws)):
        st["window_size"] = None
    else:
        st["window_size"] = [int(D.clamp(ws[0], 640, 7680)), int(D.clamp(ws[1], 400, 4320))]
    if st["gfx_msaa"] not in [v for v, _ in D.MSAA_OPTIONS]:
        st["gfx_msaa"] = 0
    if st["gfx_fps_limit"] not in [v for v, _ in D.FPS_LIMIT_OPTIONS]:
        st["gfx_fps_limit"] = 0
    s["settings"] = st
    return s


# ═══════════════════════════════════════════════════════════════════════════
#  МЕНЕДЖЕР СОХРАНЕНИЯ
# ═══════════════════════════════════════════════════════════════════════════

class SaveManager:
    def __init__(self, path=SAVE_FILE):
        self.path = path
        self.backup_path = path + ".bak"
        self.data = None
        self.dirty = False
        self._autosave_t = 0.0
        self.load_error = ""
        self.load()

    # ── файл ──────────────────────────────────────────────────────────────
    def _read(self, path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def load(self):
        raw = None
        self.load_error = ""
        for p in (self.path, self.backup_path):
            if os.path.exists(p):
                try:
                    raw = self._read(p)
                    break
                except (OSError, ValueError) as e:
                    self.load_error = f"{os.path.basename(p)}: {e}"
        if raw is None:
            self.data = default_save()
            self._apply_install_settings()
            self.dirty = True
        else:
            self.data = migrate(raw)
        return self.data

    def _apply_install_settings(self):
        """Первый запуск после установщика: взять выбранные там настройки
        (пресет графики, режим окна, громкость) из install_settings.json."""
        p = os.path.join(os.path.dirname(os.path.abspath(self.path)), "install_settings.json")
        try:
            with open(p, "r", encoding="utf-8") as f:
                extra = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(extra, dict):
            return
        if extra.get("quality") in D.QUALITY_PRESETS:
            self.set_setting("quality", extra["quality"])
        for k, v in extra.items():
            if k == "quality" or k not in DEFAULT_SETTINGS:
                continue
            if k == "window_mode" and v not in ("windowed", "borderless", "fullscreen"):
                continue
            if k in BOOL_SETTINGS:
                v = bool(v)
            elif isinstance(DEFAULT_SETTINGS[k], (int, float)) and not isinstance(v, (int, float)):
                continue
            self.set_setting(k, v)

    def save(self):
        self.data["saved"] = time.time()
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=1)
            if os.path.exists(self.path):
                try:
                    shutil.copyfile(self.path, self.backup_path)
                except OSError:
                    pass
            os.replace(tmp, self.path)
            self.dirty = False
            return True
        except OSError as e:
            self.load_error = f"Ошибка записи: {e}"
            return False

    def mark(self):
        self.dirty = True

    def autosave(self, dt):
        """Вызывать каждый кадр: сохраняет раз в AUTOSAVE_INTERVAL, если есть изменения."""
        self._autosave_t += dt
        self.data["stats"]["playtime"] += dt
        if self._autosave_t >= AUTOSAVE_INTERVAL:
            self._autosave_t = 0.0
            if self.dirty:
                self.save()

    def reset(self, keep_settings=True):
        settings = dict(self.data["settings"]) if keep_settings else dict(DEFAULT_SETTINGS)
        if not keep_settings:
            settings["window_mode"] = self.data["settings"].get("window_mode", "windowed")
        self.data = default_save()
        self.data["settings"] = settings
        self.save()

    # ── свойства ──────────────────────────────────────────────────────────
    @property
    def feathers(self):
        return self.data["feathers"]

    @property
    def sp(self):
        return self.data["sp"]

    @property
    def settings(self):
        return self.data["settings"]

    @property
    def stats(self):
        return self.data["stats"]

    @property
    def items(self):
        return self.data["items"]

    @property
    def pity(self):
        return self.data["pity"]

    @property
    def last(self):
        return self.data["last"]

    @property
    def selected(self):
        return self.data["selected"]

    @property
    def mutagens(self):
        return self.data["items"].get("mutagen", 0)

    def set_setting(self, key, value):
        if key not in DEFAULT_SETTINGS:
            return
        if key in SETTING_LIMITS:
            lo, hi = SETTING_LIMITS[key]
            value = float(D.clamp(float(value), lo, hi))
        st = self.data["settings"]
        st[key] = value
        if key == "quality" and value in D.QUALITY_PRESETS:
            st.update(D.QUALITY_PRESETS[value]["gfx"])
        elif key in D.GFX_LIMITS:
            q = st.get("quality")
            if not (q in D.QUALITY_PRESETS and D.preset_matches(st, q)):
                st["quality"] = next((p for p in D.QUALITY_ORDER if D.preset_matches(st, p)), "custom")
        self.mark()

    # ── режимы: выбор карт, звания, Эло, Hyper Bird ─────────────────────────
    def selected_maps(self, mode):
        lst = self.data["last"]["maps"].get(mode)
        if lst is None:
            lst = list(D.maps_for_mode(mode))
            self.data["last"]["maps"][mode] = lst
        return lst

    def toggle_map(self, mode, map_id):
        lst = self.selected_maps(mode)
        if map_id in lst:
            lst.remove(map_id)
        elif map_id in D.maps_for_mode(mode):
            lst.append(map_id)
        self.mark()
        return map_id in lst

    def set_maps(self, mode, maps):
        self.data["last"]["maps"][mode] = [m for m in maps if m in D.maps_for_mode(mode)]
        self.mark()

    def hyper_left(self, now=None):
        return max(0.0, self.data.get("hyper_until", 0.0) - (now or time.time()))

    def hyper_active(self, now=None):
        return self.hyper_left(now) > 0

    def buy_hyper(self, now=None):
        """Купить/продлить Hyper Bird на час. Возвращает True при успехе."""
        price = D.HYPER["price"]
        if self.data["feathers"] < price:
            return False
        now = now or time.time()
        self.data["feathers"] -= price
        self.data["hyper_until"] = max(self.data.get("hyper_until", 0.0), now) + D.HYPER["duration"]
        self.mark()
        self.save()
        return True

    def rank_state(self, mode):
        if D.MODES.get(mode, {}).get("ranked") == "elo":
            return self.data["premier"]
        return self.data["ranks"].setdefault(mode, D.new_rank_state())

    def ranked_difficulty(self, mode):
        r = D.MODES.get(mode, {}).get("ranked")
        if r == "elo":
            return D.elo_difficulty(self.data["premier"])
        if r == "rank":
            return D.rank_difficulty(self.rank_state(mode))
        return None

    def set_last(self, mode=None, map_id=None, difficulty=None, battle_track=None, cat=None):
        last = self.data["last"]
        if cat is not None:
            last["cat"] = cat
        if mode is not None:
            last["mode"] = mode
        if map_id is not None:
            last["map"] = map_id
        if difficulty is not None:
            last["difficulty"] = difficulty
        if battle_track is not None:
            last["battle_track"] = battle_track
            hist = [h for h in last.get("battle_hist", []) if isinstance(h, int)]
            hist.append(int(battle_track))
            last["battle_hist"] = hist[-4:]
        self.mark()

    # ── птицы ─────────────────────────────────────────────────────────────
    def owned(self, bird_id):
        return bird_id in self.data["birds"]

    def owned_ids(self):
        return [b for b in D.BIRD_ORDER if b in self.data["birds"]]

    def bird(self, bird_id):
        return self.data["birds"].get(bird_id)

    def select(self, bird_id):
        if self.owned(bird_id):
            self.data["selected"] = bird_id
            self.mark()
            return True
        return False

    def bird_stats(self, bird_id):
        st = self.bird(bird_id)
        if st is None:
            return D.compute_stats(bird_id, 1, D.start_stars(bird_id), False)
        return D.compute_stats(bird_id, st["level"], st["stars"], st["evolved"])

    def set_skin(self, bird_id, idx):
        st = self.bird(bird_id)
        if st is None:
            return False
        nskins = len(D.bird_skins(bird_id))
        st["skin"] = int(D.clamp(idx, 0, nskins - 1))
        self.mark()
        return True

    def add_bird(self, bird_id):
        """Выдать птицу. Если уже есть — награда за дубликат."""
        b = D.get_bird(bird_id)
        if self.owned(bird_id):
            r = D.duplicate_reward(b["wG"])
            self.data["feathers"] += r["feathers"]
            self.data["sp"] += r["sp"]
            self.mark()
            return {"new": False, "feathers": r["feathers"], "sp": r["sp"]}
        self.data["birds"][bird_id] = default_bird_state(bird_id)
        self.mark()
        return {"new": True, "feathers": 0, "sp": 0}

    # ── валюта ────────────────────────────────────────────────────────────
    def can_afford(self, price):
        return self.data["feathers"] >= price

    def spend(self, price):
        if not self.can_afford(price):
            return False
        self.data["feathers"] -= int(price)
        self.mark()
        return True

    def add_feathers(self, n):
        self.data["feathers"] = max(0, self.data["feathers"] + int(n))
        self.mark()

    def add_sp(self, n):
        self.data["sp"] = max(0, self.data["sp"] + int(n))
        self.mark()

    # ── магазин ───────────────────────────────────────────────────────────
    def buy_item(self, item_id):
        it = D.ITEMS[item_id]
        if not self.spend(it["price"]):
            need = it["price"] - self.data["feathers"]
            return False, f"Не хватает {D.fmt_int(need)} перьев"
        self.data["items"][item_id] = self.data["items"].get(item_id, 0) + 1
        self.mark()
        return True, f"Куплено: {it['name']}"

    def buy_egg(self, egg_id, rng=None):
        """Купить и открыть яйцо. Возвращает (ok, сообщение, результат|None)."""
        egg = D.EGGS[egg_id]
        if not self.spend(egg["price"]):
            need = egg["price"] - self.data["feathers"]
            return False, f"Не хватает {D.fmt_int(need)} перьев", None
        res = D.roll_egg(egg_id, self.data["pity"], rng or random)
        self.data["pity"] = res["pity"]
        self.data["stats"]["eggs"] += 1
        got = self.add_bird(res["bird"])
        result = {
            "egg": egg_id, "bird": res["bird"], "rarity": res["rarity"], "forced": res["forced"],
            "new": got["new"], "dup_feathers": got["feathers"], "dup_sp": got["sp"],
        }
        self.mark()
        return True, "", result

    def buy_bird(self, bird_id, currency):
        """Купить птицу напрямую: currency = 'sp' (свободный опыт) или 'feathers'."""
        if bird_id not in D.BIRD_BY_ID:
            return False, "Нет такой птицы"
        if self.owned(bird_id):
            return False, "Птица уже в ангаре"
        price = D.bird_price(bird_id)
        if currency == "sp":
            cost = price["sp"]
            if self.data["sp"] < cost:
                return False, f"Не хватает {D.fmt_int(cost - self.data['sp'])} {D.SP_NAME}"
            self.data["sp"] -= cost
        elif currency == "feathers":
            cost = price["feathers"]
            if not self.spend(cost):
                return False, f"Не хватает {D.fmt_int(cost - self.data['feathers'])} перьев"
        else:
            return False, "Неизвестная валюта"
        self.add_bird(bird_id)
        self.data["stats"]["bought"] = self.data["stats"].get("bought", 0) + 1
        self.mark()
        return True, f"{D.get_bird(bird_id)['name']} теперь в ангаре!"

    # ── прокачка ──────────────────────────────────────────────────────────
    def level_up(self, bird_id):
        st = self.bird(bird_id)
        if st is None:
            return False, "Птица не открыта"
        ok, msg = D.can_level_up(st["level"], st["stars"], st["xp"])
        if not ok:
            return False, msg
        st["xp"] -= D.level_cost(st["level"])
        st["level"] += 1
        self.mark()
        return True, f"{D.bird_display_name(bird_id, st['evolved'])}: уровень {st['level']}!"

    def star_up(self, bird_id):
        st = self.bird(bird_id)
        if st is None:
            return False, "Птица не открыта"
        ok, msg = D.can_star_up(st["level"], st["stars"], self.data["sp"], self.data["items"])
        if not ok:
            return False, msg
        req = D.STAR_REQUIREMENTS[st["stars"] + 1]
        self.data["sp"] -= req["sp"]
        self.data["items"][req["item"]] -= 1
        st["stars"] += 1
        self.mark()
        slot = D.SLOTS[st["stars"] - 1]
        return True, f"★{st['stars']} {D.STARS[st['stars']]['name']}! Открыт слот {slot['label']}"

    def evolve(self, bird_id):
        st = self.bird(bird_id)
        if st is None:
            return False, "Птица не открыта"
        ok, msg = D.can_evolve(bird_id, st["level"], st["stars"], self.mutagens, st["evolved"])
        if not ok:
            return False, msg
        self.data["items"]["mutagen"] -= 1
        st["evolved"] = True
        self.data["stats"]["mutagens"] += 1
        self.data["stats"]["evolutions"] += 1
        self.mark()
        return True, D.evolution_line(bird_id)

    # ── бой ───────────────────────────────────────────────────────────────
    def apply_battle(self, result):
        """
        result — dict из battle.py: bird, mode, won, place, total, kills, damage, wave,
        rewards {feathers, xp, sp}, died.
        """
        bid = result["bird"]
        st = self.bird(bid)
        rw = result["rewards"]
        self.data["feathers"] += rw["feathers"]
        self.data["sp"] += rw["sp"]
        if st is not None:
            st["xp"] += rw["xp"]
            st["battles"] += 1
            st["kills"] += result.get("kills", 0)
            if result.get("won"):
                st["wins"] += 1
        s = self.data["stats"]
        s["battles"] += 1
        s["kills"] += result.get("kills", 0)
        s["damage"] += int(result.get("damage", 0))
        if result.get("won"):
            s["wins"] += 1
        if result.get("died"):
            s["deaths"] += 1
        base = D.mode_base(result.get("mode"))
        if base in ("br", "carpet") and result.get("place", 99) <= 3:
            s["top3"] += 1
        if base == "waves":
            s["best_wave"] = max(s["best_wave"], int(result.get("wave", 0)))
        msgs = []
        mode = result.get("mode")
        ranked = D.MODES.get(mode, {}).get("ranked")
        if ranked and not result.get("abandoned"):
            rf, ra = int(result.get("rounds_for", 0)), int(result.get("rounds_against", 0))
            if ranked == "elo":
                before = dict(self.data["premier"])
                st2, m2, delta = D.elo_update(before, bool(result.get("won")), rf, ra)
                self.data["premier"] = st2
                result["rank_before"], result["rank_after"], result["elo_delta"] = before, dict(st2), delta
            else:
                before = dict(self.rank_state(mode))
                st2, m2 = D.rank_update(before, bool(result.get("won")), rf, ra)
                self.data["ranks"][mode] = st2
                result["rank_before"], result["rank_after"] = before, dict(st2)
            msgs += m2
        elif ranked and result.get("abandoned"):
            # досрочный выход из рейтингового матча — как поражение
            if ranked == "elo":
                before = dict(self.data["premier"])
                st2, m2, delta = D.elo_update(before, False, 0, D.MODES[mode]["rounds"])
                self.data["premier"] = st2
                result["rank_before"], result["rank_after"], result["elo_delta"] = before, dict(st2), delta
            else:
                before = dict(self.rank_state(mode))
                st2, m2 = D.rank_update(before, False, 0, D.MODES[mode]["rounds"])
                self.data["ranks"][mode] = st2
                result["rank_before"], result["rank_after"] = before, dict(st2)
            msgs += m2
        self.mark()
        self.save()
        return msgs

    def next_hint(self, bird_id):
        st = self.bird(bird_id)
        if st is None:
            return ""
        return D.next_goal_hint(bird_id, st["level"], st["stars"], st["xp"], self.data["sp"],
                                self.data["items"], self.mutagens, st["evolved"])

    def upgrade_ready(self, bird_id):
        """Есть ли что прокачать прямо сейчас (для значка на кнопке)."""
        st = self.bird(bird_id)
        if st is None:
            return False
        if D.can_level_up(st["level"], st["stars"], st["xp"])[0]:
            return True
        if st["stars"] < D.MAX_STARS and D.can_star_up(st["level"], st["stars"], self.data["sp"],
                                                       self.data["items"])[0]:
            return True
        return D.can_evolve(bird_id, st["level"], st["stars"], self.mutagens, st["evolved"])[0]

    # ── админка ───────────────────────────────────────────────────────────
    def admin_feathers(self, n):
        self.add_feathers(n)
        return f"+{D.fmt_int(n)} перьев"

    def admin_sp(self, n):
        self.add_sp(n)
        return f"+{D.fmt_int(n)} SP"

    def admin_item(self, item_id, n=1):
        self.data["items"][item_id] = self.data["items"].get(item_id, 0) + n
        self.mark()
        return f"+{n} {D.ITEMS[item_id]['name']}"

    def admin_all_feather_items(self, n=1):
        for iid, it in D.ITEMS.items():
            if it["kind"] == "feather":
                self.data["items"][iid] += n
        self.mark()
        return f"+{n} каждого пера-предмета"

    def admin_bird(self, bird_id):
        if self.owned(bird_id):
            return f"{D.get_bird(bird_id)['name']} уже есть"
        self.data["birds"][bird_id] = default_bird_state(bird_id)
        self.mark()
        return f"Выдана птица: {D.get_bird(bird_id)['name']}"

    def admin_all_birds(self):
        n = 0
        for bid in D.BIRD_ORDER:
            if not self.owned(bid):
                self.data["birds"][bid] = default_bird_state(bid)
                n += 1
        self.mark()
        return f"Выдано птиц: {n}"

    def admin_max_bird(self, bird_id):
        st = self.bird(bird_id)
        if st is None:
            self.admin_bird(bird_id)
            st = self.bird(bird_id)
        st["stars"] = D.MAX_STARS
        st["level"] = D.MAX_LEVEL
        self.mark()
        return f"{D.get_bird(bird_id)['name']}: 50 ур., ★6"

    def admin_xp(self, bird_id, n):
        st = self.bird(bird_id)
        if st is None:
            return "Птица не открыта"
        st["xp"] += n
        self.mark()
        return f"+{n} опыта птице"

    def admin_reset_pity(self):
        self.data["pity"] = D.new_pity()
        self.mark()
        return "Пити-счётчики сброшены"


if __name__ == "__main__":
    import tempfile
    tmpd = tempfile.mkdtemp()
    sm = SaveManager(os.path.join(tmpd, "save.json"))
    print("Новый сейв:", sm.feathers, "перьев,", sm.owned_ids())
    sm.admin_feathers(20000)
    print(sm.buy_egg("legendary", random.Random(3))[2])
    print(sm.buy_item("feather_silver"))
    sm.admin_xp("pigeon", 10000)
    for _ in range(6):
        print(sm.level_up("pigeon"))
    sm.admin_sp(1000)
    print(sm.star_up("pigeon"))
    sm.save()
    sm2 = SaveManager(os.path.join(tmpd, "save.json"))
    print("Перезагрузка:", sm2.bird("pigeon"))
    old = {"coins": 777, "owned": ["pigeon", "crow", "nonexistent"], "levels": {"crow": 99}}
    print("Миграция v1:", migrate(old)["birds"]["crow"], migrate(old)["feathers"])
    print("Миграция v2:", migrate({"version": 2, "birds": {"owl": {"level": 3}}, "mutagens": 2})["items"]["mutagen"])
