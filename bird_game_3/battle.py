# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.8 — battle.py
Бой: режимы (баттл-рояль, дуэль, нашествие, 5×5), красная зона, волны и
боссы, камера от третьего лица, HUD (миникарта, HP, стамина, статусы,
способности, килфид, цифры урона, предупреждения зоны), хитстоп, тряска,
слоумо финального убийства, наблюдение за союзниками, пауза, итоги.
"""

import math
import random
import time as _time

from panda3d.core import Point2, Point3
from ursina import (Entity, Vec3, Color, Text, camera, scene, mouse, held_keys, window, destroy,
                    application, Texture)

import data as D
import models as M
import world as W
import entities as EN
import abilities as A
import ai as AI

UI = D.UI

# раскладка: кириллица -> латиница (чтобы управление работало в русской раскладке)
RU_KEYS = {"w": "ц", "a": "ф", "s": "ы", "d": "в", "q": "й", "e": "у", "r": "к", "f": "а", "c": "с", "p": "з"}
RU_TO_EN = {v: k for k, v in RU_KEYS.items()}


def held(k):
    return held_keys[k] or (k in RU_KEYS and held_keys[RU_KEYS[k]])


def norm_key(key):
    base = key.replace(" up", "").replace(" hold", "")
    suffix = key[len(base):]
    if base in RU_TO_EN:
        return RU_TO_EN[base] + suffix
    return key


# ═══════════════════════════════════════════════════════════════════════════
#  ЗОНА
# ═══════════════════════════════════════════════════════════════════════════

class Zone:
    def __init__(self, battle, mode):
        self.battle = battle
        w = battle.world
        self.R = w.R
        self.cx, self.cz = 0.0, 0.0
        self.tx, self.tz = 0.0, 0.0
        self.radius = self.R * 1.02
        self.start_radius = self.radius
        self.target_radius = self.radius
        self.sx, self.sz = 0.0, 0.0
        self.phase = -1
        self.t = 0.0
        self.shrinking = False
        self.active = True
        self.wait_before = 0.0
        self.final = False
        if mode == "br":
            self.phases = list(D.ZONE["phases_br"])
        elif mode == "team":
            self.phases = list(D.ZONE["phases_team"])
            self.wait_before = D.MODES["team"]["zone_after"]
        elif mode == "duel":
            self.phases = list(D.ZONE["phases_duel"])
            self.radius = self.R * 0.55
            self.start_radius = self.radius
            self.target_radius = self.radius
            self.wait_before = D.MODES["duel"]["sudden_death"]
        else:
            self.phases = []
            self.active = False
        self.sudden = mode == "duel"
        self.announced = False
        # визуал: стена и кольцо
        self.wall = M.E(M.shared_mesh("open_cyl"), parent=battle.root, color=UI["zone"], emissive=1.0, alpha=0.22,
                        fog=False)
        M.make_additive(self.wall)
        self.ring = M.E(M.shared_mesh("ring_thin"), parent=battle.root, color=UI["zone_edge"], emissive=1.0, alpha=0.9,
                        fog=False)
        self.next_ring = M.E(M.shared_mesh("ring_thin"), parent=battle.root, color="#ffffff", emissive=1.0, alpha=0.55,
                             fog=False)
        self.next_ring.enabled = False
        self.wall.enabled = self.active
        self.ring.enabled = self.active
        self._apply()

    def _apply(self):
        h = self.battle.world.ceiling + 60
        self.wall.position = (self.cx, -20, self.cz)
        self.wall.scale = (max(self.radius, 0.05), h, max(self.radius, 0.05))
        self.ring.position = (self.cx, 0.4, self.cz)
        self.ring.scale = (max(self.radius, 0.05), 1, max(self.radius, 0.05))
        if self.shrinking or (self.phase >= 0 and self.target_radius < self.radius):
            self.next_ring.enabled = True
            self.next_ring.position = (self.tx, 0.5, self.tz)
            self.next_ring.scale = (max(self.target_radius, 0.05), 1, max(self.target_radius, 0.05))
        else:
            self.next_ring.enabled = False

    def update(self, dt):
        if not self.active:
            return
        if self.wait_before > 0:
            self.wait_before -= dt
            if self.wait_before <= 0:
                self._next_phase()
            return
        if self.phase < 0:
            self._next_phase()
            return
        if self.phase >= len(self.phases):
            return
        wait, shrink, frac = self.phases[self.phase]
        self.t += dt
        if self.t < wait:
            self.shrinking = False
        elif self.t < wait + shrink:
            if not self.shrinking:
                self.shrinking = True
                self.battle.on_zone_shrink(self.phase)
            k = (self.t - wait) / max(shrink, 0.01)
            self.radius = self.start_radius + (self.target_radius - self.start_radius) * k
            self.cx = self.sx + (self.tx - self.sx) * k
            self.cz = self.sz + (self.tz - self.sz) * k
        else:
            self.radius = self.target_radius
            self.cx, self.cz = self.tx, self.tz
            self._next_phase()
        self._apply()

    def _next_phase(self):
        self.phase += 1
        self.t = 0.0
        self.shrinking = False
        if self.phase >= len(self.phases):
            return
        wait, shrink, frac = self.phases[self.phase]
        self.start_radius = self.radius
        self.sx, self.sz = self.cx, self.cz
        self.target_radius = self.R * frac
        # новый центр — внутри текущего круга
        slack = max(0.0, self.radius - self.target_radius) * 0.6
        a = random.uniform(0, math.tau)
        d = random.uniform(0, slack)
        self.tx = self.cx + math.cos(a) * d
        self.tz = self.cz + math.sin(a) * d
        if self.target_radius <= 0.01:
            self.tx, self.tz = self.cx, self.cz
        if self.phase >= D.ZONE["final_phase_from"] or (self.sudden and self.phase >= 0):
            self.final = True
        self.battle.on_zone_phase(self.phase)
        self._apply()

    def dist_out(self, x, z):
        """>0 — снаружи на столько метров; <0 — внутри."""
        return math.hypot(x - self.cx, z - self.cz) - self.radius

    def destroy(self):
        destroy(self.wall)
        destroy(self.ring)
        destroy(self.next_ring)


# ═══════════════════════════════════════════════════════════════════════════
#  КАМЕРА
# ═══════════════════════════════════════════════════════════════════════════

class CameraRig:
    def __init__(self, battle):
        self.battle = battle
        self.yaw = 0.0
        self.pitch = 8.0
        self.dist = 7.5
        self.zoom = 1.0
        self.trauma = 0.0
        self.pos = Vec3(0, 10, -10)
        self.look = Vec3(0, 0, 0)
        self.fov = 80.0
        self.target = None
        camera.parent = scene
        camera.rotation = (0, 0, 0)
        camera.fov = 80
        camera.clip_plane_near = 0.1
        camera.clip_plane_far = 2500

    def shake(self, amount):
        k = float(self.battle.settings.get("camera_shake", 1.0))
        self.trauma = min(1.0, self.trauma + amount * k)

    def update(self, dt, follow, mouse_ok=True):
        s = self.battle.settings
        if mouse_ok and mouse.locked:
            sens = float(s.get("sensitivity", 1.0))
            inv = -1 if s.get("invert_y") else 1
            mv = mouse.velocity
            self.yaw += mv[0] * 220 * sens
            self.pitch += mv[1] * 160 * sens * inv
            self.pitch = D.clamp(self.pitch, -65, 70)
        b = follow
        if b is None:
            return
        size = b.model.height * b.model.scale_y
        dist = (4.2 + size * 2.4) * self.zoom
        pivot = b.pos + Vec3(0, size * 0.85 + 0.6, 0)
        fwd = EN.look_dir(self.yaw, -self.pitch)
        want = pivot - fwd * dist
        # не залезать в стены
        w = self.battle.world
        hit = w.ray_hit(pivot, want, 0.5)
        if hit is not None:
            want = pivot + (want - pivot) * max(0.12, hit - 0.08)
        gy = w.ground_y(want.x, want.z) + 0.4
        if want.y < gy:
            want = Vec3(want.x, gy, want.z)
        k = min(1.0, dt * 14)
        self.pos = self.pos + (want - self.pos) * k
        self.look = pivot
        # тряска (+ яд)
        tr = self.trauma
        if b.alive and "poison" in b.status:
            tr = max(tr, D.ELEMENTS["poison"]["cam_shake"] * 0.6 * float(s.get("camera_shake", 1.0)))
        shake = tr * tr
        t = _time.time()
        off = Vec3(math.sin(t * 37.1) * shake * 0.45, math.sin(t * 41.7 + 1.3) * shake * 0.45, 0)
        camera.position = self.pos + off
        camera.lookAt(self.look + off * 0.5, Vec3(0, 1, 0))
        camera.rotation_z = math.sin(t * 23.0) * shake * 3.0
        self.trauma = max(0.0, self.trauma - dt * 1.6)
        # FOV от скорости
        hs = b.vel.length() if b.alive else 0.0
        target_fov = 78 + D.clamp((hs - b.spd) / max(b.spd, 1), 0, 1) * 14 + (6 if b.sprinting else 0)
        self.fov += (target_fov - self.fov) * min(1.0, dt * 4)
        camera.fov = self.fov

    def aim(self, b):
        """Направление прицела игрока: через центр экрана в точку на 45 м."""
        fwd = EN.look_dir(self.yaw, -self.pitch)
        cam = camera.world_position
        far = cam + fwd * 60.0
        hit = self.battle.world.ray_hit(cam + fwd * 2.0, far, 1.5)
        if hit is not None:
            far = cam + fwd * (2.0 + 58.0 * hit)
        eye = b.eye()
        to = far - eye
        if to.length() < 3.0:
            to = fwd
        return EN.yaw_of(to), EN.pitch_of(to)


def world_to_ui(p):
    try:
        rel = base.cam.getRelativePoint(base.render, Point3(p[0], p[1], p[2]))
    except Exception:
        return None
    if rel[1] <= 0.15:
        return None
    p2 = Point2()
    if not base.camLens.project(rel, p2):
        return None
    return (p2[0] * window.aspect_ratio * 0.5, p2[1] * 0.5)


# ═══════════════════════════════════════════════════════════════════════════
#  HUD
# ═══════════════════════════════════════════════════════════════════════════

class HUD:
    def __init__(self, battle):
        self.battle = battle
        self.root = Entity(parent=camera.ui)
        ar = window.aspect_ratio
        self.ar = ar
        self.left = -ar / 2
        self.right = ar / 2
        b = battle.player
        # ── перекрестье
        self.cross = Entity(parent=self.root)
        for ang in (0, 90, 180, 270):
            Entity(parent=self.cross, model="quad", scale=(0.012, 0.0025), rotation_z=ang,
                   position=(math.cos(math.radians(ang)) * 0.014, math.sin(math.radians(ang)) * 0.014),
                   color=M.col("#ffffff", 0.85))
        Entity(parent=self.cross, model="quad", scale=0.003, color=M.col("#ffffff", 0.9))
        self.hitmark = Entity(parent=self.root)
        for ang in (45, 135, 225, 315):
            Entity(parent=self.hitmark, model="quad", scale=(0.014, 0.003), rotation_z=ang,
                   position=(math.cos(math.radians(ang)) * 0.018, math.sin(math.radians(ang)) * 0.018),
                   color=M.col("#ffffff"))
        self.hitmark.enabled = False
        self.hit_t = 0.0
        # ── виньетки
        self.vig_red = Entity(parent=self.root, model="quad", scale=(ar, 1), color=M.col("#ff0000", 0.0), z=1)
        self.vig_zone = Entity(parent=self.root, model="quad", scale=(ar, 1), color=M.col("#ff3b1f", 0.0), z=1)
        self.vig_poison = Entity(parent=self.root, model="quad", scale=(ar, 1), color=M.col("#84cc16", 0.0), z=1)
        self.vig_flash = Entity(parent=self.root, model="quad", scale=(ar, 1), color=M.col("#ffffff", 0.0), z=0.9)
        self.flash_t = 0.0
        self._vignette_frame()
        # ── линии ветра
        self.wind = []
        for i in range(18):
            e = Entity(parent=self.root, model="quad", scale=(0.002, 0.06), color=M.col("#ffffff", 0.0), z=0.5)
            e.k = random.random()
            e.ang = random.uniform(0, 360)
            self.wind.append(e)
        # ── HP / стамина / статусы
        y_hp = -0.372
        self.name_lbl = M.label("", self.root, (-0.25, y_hp + 0.048), 0.95, UI["text"], bold=True)
        self.lvl_lbl = M.label("", self.root, (0.25, y_hp + 0.048), 0.85, UI["text_dim"], origin=(0.5, 0.5))
        self.hp_bar = M.Bar(self.root, (0, y_hp), (0.5, 0.026), UI["hp"], radius=0.008, border=UI["border"])
        self.hp_txt = M.label("", self.root, (0, y_hp), 0.8, "#ffffff", origin=(0, 0), z=-0.03, bold=True)
        self.sh_bar = M.Bar(self.root, (0, y_hp + 0.017), (0.5, 0.006), UI["shield"], bg_alpha=0.0, radius=0.003)
        self.st_bar = M.Bar(self.root, (0, y_hp - 0.024), (0.5, 0.009), UI["stamina"], radius=0.004)
        self.chips = []
        self.chip_key = None
        self.chip_y = y_hp + 0.085
        # ── способности
        self.slots = []
        n = 7
        sz = 0.066
        gap = 0.01
        x0 = -(n * sz + (n - 1) * gap) / 2 + sz / 2
        y = -0.455
        for i in range(n):
            x = x0 + i * (sz + gap)
            if i < 6:
                ab = b.abilities[i]
                a = D.ABILITIES[ab]
                key = D.SLOTS[i]["label"]
                abbr = a["abbr"]
                c = a["color"]
            else:
                ab = None
                key = "C"
                sk = b.cls_skill
                abbr = sk["name"][:3].upper()
                c = D.CLASSES[b.cls]["color"]
            p = M.Panel(self.root, (x, y), (sz, sz), color="#0b1222", alpha=0.85, border=c, radius=0.01)
            p.color_c = c
            p.key_lbl = M.label(key, p, (-sz / 2 + 0.006, sz / 2 - 0.004), 0.62, UI["text_dim"], z=-0.02)
            p.abbr = M.label(abbr, p, (0, -0.004), 0.82, c, origin=(0, 0), z=-0.02, bold=True)
            p.cd_fill = Entity(parent=p, model="quad", origin=(0, -0.5), y=-sz / 2, scale=(sz, 1e-4),
                               color=M.col("#000000", 0.62), z=-0.01)
            p.cd_txt = M.label("", p, (0, -0.004), 0.95, "#ffffff", origin=(0, 0), z=-0.03, bold=True)
            p.lock = M.label("", p, (0, -0.02), 0.6, UI["text_mute"], origin=(0, 0), z=-0.03)
            p.idx = i
            self.slots.append(p)
        # ── верхняя левая панель режима
        self.mode_panel = M.Panel(self.root, (self.left + 0.215, 0.435), (0.39, 0.095), alpha=0.7)
        self.mode_lbl = M.label("", self.mode_panel, (-0.18, 0.038), 0.72, UI["cyan"], bold=True)
        self.info_lbl = M.label("", self.mode_panel, (-0.18, 0.008), 0.92, UI["text"], bold=True)
        self.info2_lbl = M.label("", self.mode_panel, (-0.18, -0.024), 0.68, UI["text_dim"])
        # ── командный счёт
        self.team_lbl = M.label("", self.root, (0, 0.47), 1.2, UI["text"], origin=(0, 0.5), bold=True)
        self.zone_name = M.label("", self.root, (0, 0.43), 0.8, UI["amber"], origin=(0, 0.5))
        # ── миникарта
        ms = 0.27
        self.ms = ms
        mx, my = self.right - ms / 2 - 0.02, 0.5 - ms / 2 - 0.02
        self.mini = M.Panel(self.root, (mx, my), (ms + 0.01, ms + 0.01), alpha=0.78, radius=0.012)
        img = battle.world.minimap_image(256)
        self.mini_tex = Texture(img)
        Entity(parent=self.mini, model="quad", texture=self.mini_tex, scale=(ms, ms), z=-0.005)
        self.mini_scale = ms / (2 * battle.world.R * 1.08)
        self.mini_zone = Entity(parent=self.mini, model=M.shared_mesh("ring_thin"), rotation_x=-90,
                                color=M.col(UI["zone_edge"]), z=-0.01)
        self.mini_next = Entity(parent=self.mini, model=M.shared_mesh("ring_thin"), rotation_x=-90,
                                color=M.col("#ffffff", 0.7), z=-0.011)
        self.mini_dots = []
        for i in range(len(battle.birds) + 16):
            d = Entity(parent=self.mini, model="quad", scale=0.008, color=M.col(UI["enemy"]), z=-0.02)
            d.enabled = False
            self.mini_dots.append(d)
        self.mini_player = Entity(parent=self.mini, model=M.shared_mesh("cone"), rotation_x=-90, scale=(0.014, 0.022, 0.001),
                                  color=M.col(UI["cyan"]), z=-0.03)
        # ── килфид
        self.feed = []
        self.feed_y0 = my - ms / 2 - 0.035
        # ── объявления и предупреждения
        self.banner = M.label("", self.root, (0, 0.27), 2.2, "#ffffff", origin=(0, 0), bold=True, z=-0.05)
        self.banner_sub = M.label("", self.root, (0, 0.215), 1.1, UI["text_dim"], origin=(0, 0), z=-0.05)
        self.banner_t = 0.0
        self.warn = M.label("", self.root, (0, 0.14), 1.15, UI["amber"], origin=(0, 0), bold=True, z=-0.05)
        self.warn_bg = M.ui_rect(self.root, (0, 0.14), (0.9, 0.05), "#000000", 0.0, 0.012, z=-0.04)
        self.spec_lbl = M.label("", self.root, (0, -0.3), 1.0, UI["cyan"], origin=(0, 0), bold=True)
        self.fps_lbl = M.label("", self.root, (self.left + 0.02, -0.47), 0.7, UI["text_mute"])
        self.track_lbl = M.label("", self.root, (self.left + 0.025, 0.372), 0.6, UI["text_mute"])
        # ── цифры урона
        self.nums = []
        # ── таблица (TAB)
        self.board = None
        self.board_shown = False
        self._t = 0.0

    def _vignette_frame(self):
        """Красная рамка (низкое HP) — 4 градиентные полосы."""
        ar = self.ar
        self.edges = Entity(parent=self.root, z=0.8)
        c1 = (1, 0, 0, 0.55)
        c0 = (1, 0, 0, 0.0)
        Entity(parent=self.edges, model=M.gradient_mesh(ar, 0.22, c1, c0, horizontal=False), y=-0.5 + 0.11)
        Entity(parent=self.edges, model=M.gradient_mesh(ar, 0.22, c0, c1, horizontal=False), y=0.5 - 0.11)
        Entity(parent=self.edges, model=M.gradient_mesh(0.25, 1, c1, c0), x=-ar / 2 + 0.125)
        Entity(parent=self.edges, model=M.gradient_mesh(0.25, 1, c0, c1), x=ar / 2 - 0.125)
        for e in self.edges.children:
            M.make_transparent(e)
        self.edges.alpha_k = 0.0
        self.edges.enabled = False

    # ── события ──────────────────────────────────────────────────────────
    def announce(self, text, sub="", color="#ffffff", t=2.4):
        M.set_text(self.banner, text)
        self.banner.color = M.col(color)
        M.set_text(self.banner_sub, sub)
        self.banner_t = t
        self.banner.scale = 2.6

    def hit_marker(self, kill=False):
        self.hit_t = 0.18 if not kill else 0.35
        self.hitmark.enabled = True
        for c in self.hitmark.children:
            c.color = M.col("#ff4d4d" if kill else "#ffffff")

    def flash(self, color="#ffffff", a=0.35):
        self.flash_t = 0.25
        self.vig_flash.color = M.col(color, a)

    def add_feed(self, killer, victim, ab_abbr=""):
        b = self.battle
        y = self.feed_y0
        x = self.right - 0.02
        p = b.player
        kc = UI["text"]
        vc = UI["text"]
        if killer is p:
            kc = UI["cyan"]
        elif killer is not None and b.mode == "team":
            kc = UI["ally"] if killer.team == b.player_team else UI["enemy"]
        if victim is p:
            vc = UI["cyan"]
        elif b.mode == "team":
            vc = UI["ally"] if victim.team == b.player_team else UI["enemy"]
        kname = killer.name if killer is not None else "Зона"
        txt = f"{kname}  »  {victim.name}"
        e = Entity(parent=self.root, position=(x, y, -0.02))
        bg = M.ui_rect(e, (0, 0), (0.01, 0.034), "#000000", 0.55, 0.008)
        t1 = M.label(kname, e, (0, 0), 0.72, kc, origin=(0.5, 0), bold=True)
        t2 = M.label("»", e, (0, 0), 0.72, UI["text_dim"], origin=(0.5, 0))
        t3 = M.label(victim.name, e, (0, 0), 0.72, vc, origin=(0.5, 0), bold=True)
        w3 = M.text_width(t3)
        w2 = M.text_width(t2)
        w1 = M.text_width(t1)
        t3.x = -0.01
        t2.x = -0.01 - w3 - 0.012
        t1.x = t2.x - w2 - 0.012
        total = w1 + w2 + w3 + 0.045
        bg.scale_x = total
        bg.x = -total / 2 + 0.004
        e.t = D.COMBAT["killfeed_time"]
        self.feed.insert(0, e)
        while len(self.feed) > D.COMBAT["killfeed_size"]:
            destroy(self.feed.pop())
        for i, f in enumerate(self.feed):
            f.y = self.feed_y0 - i * 0.04

    def damage_number(self, pos, amount, color="#ffffff", crit=False, big=False):
        if amount < 0.5:
            return
        txt = str(int(round(amount)))
        s = 1.05 if not big else 1.35
        if crit:
            s *= 1.3
            txt += "!"
        t = M.label(txt, self.root, (0, 0), s, color, origin=(0, 0), bold=True, z=-0.06)
        t.wpos = Vec3(pos) + Vec3(random.uniform(-0.4, 0.4), random.uniform(0.2, 0.6), random.uniform(-0.4, 0.4))
        t.life = D.COMBAT["dmg_number_life"]
        t.t = 0.0
        t.s0 = s
        t.vy = random.uniform(1.6, 2.4)
        self.nums.append(t)
        if len(self.nums) > 40:
            destroy(self.nums.pop(0))

    # ── кадр ─────────────────────────────────────────────────────────────
    def update(self, dt, rdt):
        b = self.battle
        p = b.view_bird()
        me = b.player
        self._t += rdt
        # HP / стамина
        if p is not None:
            M.set_text(self.name_lbl, p.name if p is not me else p.display)
            M.set_text(self.lvl_lbl, f"Ур. {p.level}  ★{p.stars}")
            k = max(0.0, p.hp / p.max_hp)
            col = UI["hp"] if k > 0.5 else (UI["hp_mid"] if k > 0.25 else UI["hp_low"])
            self.hp_bar.set(k, col)
            self.hp_bar.tick(rdt)
            M.set_text(self.hp_txt, f"{int(max(0, math.ceil(p.hp)))} / {int(p.max_hp)}")
            self.sh_bar.set(min(1.0, p.shield / p.max_hp))
            self.st_bar.set(p.stamina / D.STAMINA["max"],
                            UI["stamina"] if p.stamina > D.STAMINA["min_to_sprint"] else UI["hp_low"])
            self._update_chips(p)
            self._update_slots(p)
        # перекрестье
        self.cross.enabled = me.alive and not b.paused
        if self.hit_t > 0:
            self.hit_t -= rdt
            if self.hit_t <= 0:
                self.hitmark.enabled = False
        # виньетки
        lowk = 0.0
        if me.alive:
            f = me.hp / me.max_hp
            if f < D.COMBAT["low_hp"]:
                lowk = (1 - f / D.COMBAT["low_hp"]) * (0.65 + 0.35 * math.sin(self._t * 6))
        self.edges.enabled = lowk > 0.005
        if lowk > 0.005:
            for e in self.edges.children:
                e.color = Color(1, 1, 1, lowk)
        zk = 0.0
        if me.alive and b.zone is not None and b.zone.active and b.zone.dist_out(me.pos.x, me.pos.z) > 0:
            zk = 0.22 + 0.08 * math.sin(self._t * 10)
        self.vig_zone.color = M.col("#ff3b1f", zk)
        pk = 0.12 if (me.alive and "poison" in me.status) else 0.0
        self.vig_poison.color = M.col("#84cc16", pk)
        if self.flash_t > 0:
            self.flash_t -= rdt
            c = self.vig_flash.color
            self.vig_flash.color = Color(c[0], c[1], c[2], max(0.0, c[3] * (self.flash_t / 0.25)))
        # ветер
        speed_k = 0.0
        if me.alive and me.state == "fly":
            speed_k = D.clamp((me.vel.length() - me.spd * 0.9) / (me.spd * 0.7), 0.0, 1.0)
            if me.sprinting:
                speed_k = max(speed_k, 0.55)
            if me.forced is not None:
                speed_k = 1.0
        for e in self.wind:
            e.k += rdt * (1.2 + speed_k * 2.5)
            if e.k > 1.0:
                e.k = random.uniform(0, 0.15)
                e.ang = random.uniform(0, 360)
            r = 0.25 + e.k * 0.55
            a = math.radians(e.ang)
            e.position = (math.cos(a) * r * self.ar * 0.5, math.sin(a) * r * 0.55, 0.5)
            e.rotation_z = -e.ang + 90
            e.scale_y = 0.03 + speed_k * 0.09
            e.color = M.col("#ffffff", speed_k * 0.35 * math.sin(e.k * math.pi))
        # режим
        self._update_mode_panel()
        # миникарта
        self._update_minimap()
        # килфид
        for f in list(self.feed):
            f.t -= rdt
            if f.t <= 0:
                self.feed.remove(f)
                destroy(f)
        # баннер
        if self.banner_t > 0:
            self.banner_t -= rdt
            self.banner.scale = max(2.2, self.banner.scale_x - rdt * 3)
            a = min(1.0, self.banner_t / 0.5)
            c = self.banner.color
            self.banner.color = Color(c[0], c[1], c[2], a)
            self.banner_sub.color = M.col(UI["text_dim"], a)
            if self.banner_t <= 0:
                M.set_text(self.banner, "")
                M.set_text(self.banner_sub, "")
        # предупреждение зоны
        txt, wc = "", UI["amber"]
        if me.alive and b.zone is not None and b.zone.active:
            dout = b.zone.dist_out(me.pos.x, me.pos.z)
            if dout > 0:
                txt, wc = D.ZONE_WARN_IN, UI["red"]
            elif dout > -D.ZONE["edge_warn"]:
                txt, wc = D.ZONE_WARN_EDGE, UI["amber"]
        M.set_text(self.warn, txt)
        self.warn.color = M.col(wc, 0.75 + 0.25 * math.sin(self._t * 8))
        if txt:
            self.warn_bg.scale_x = M.text_width(self.warn) + 0.05
            self.warn_bg.color = M.col("#000000", 0.55)
        else:
            self.warn_bg.color = M.col("#000000", 0.0)
        # цифры урона
        alive = []
        for t in self.nums:
            t.t += rdt
            if t.t >= t.life:
                destroy(t)
                continue
            t.wpos = t.wpos + Vec3(0, t.vy * rdt, 0)
            sp = world_to_ui(t.wpos)
            if sp is None:
                t.enabled = False
            else:
                t.enabled = True
                t.position = (sp[0], sp[1], -0.06)
                k = t.t / t.life
                pop = 1.0 + 0.5 * max(0.0, 1 - k * 6)
                t.scale = t.s0 * pop
                c = t.color
                t.color = Color(c[0], c[1], c[2], 1.0 - max(0.0, (k - 0.6) / 0.4))
            alive.append(t)
        self.nums = alive
        # наблюдение
        if b.spectating and b.spec_target is not None:
            M.set_text(self.spec_lbl, f"Наблюдение: {b.spec_target.name} — ПРОБЕЛ: следующий союзник")
        else:
            M.set_text(self.spec_lbl, "")
        # FPS
        if b.settings.get("show_fps"):
            M.set_text(self.fps_lbl, f"FPS {int(1.0 / max(rdt, 1e-4))}")
        else:
            M.set_text(self.fps_lbl, "")
        # таблица
        show_board = held_keys["tab"] and not b.paused
        if show_board and not self.board_shown:
            self._make_board()
        elif not show_board and self.board_shown:
            destroy(self.board)
            self.board = None
            self.board_shown = False

    def _update_chips(self, p):
        names = [n for n in p.status_names() if n in D.STATUSES]
        key = tuple(names)
        if key != self.chip_key:
            for c in self.chips:
                destroy(c)
            self.chips = []
            self.chip_key = key
            x = 0.0
            widths = []
            for n in names:
                st = D.STATUSES[n]
                c = M.Chip(st["abbr"], self.root, (0, self.chip_y), st["color"], "#0b1222", h=0.026, scale=0.62,
                           alpha=0.92)
                c.status = n
                self.chips.append(c)
                widths.append(c.w)
            total = sum(widths) + 0.006 * max(0, len(widths) - 1)
            x = -total / 2
            for c, w in zip(self.chips, widths):
                c.x = x
                x += w + 0.006
        if int(self._t * 5) != getattr(self, "_chip_tick", -1):
            self._chip_tick = int(self._t * 5)
            for c in self.chips:
                n = c.status
                st = D.STATUSES[n]
                s = p.status.get(n)
                if s is not None and s.get("t", 0) < 30:
                    M.set_text(c.lbl, f"{st['abbr']} {s['t']:.0f}")
                else:
                    M.set_text(c.lbl, st["abbr"])

    def _update_slots(self, p):
        for sl in self.slots:
            i = sl.idx
            if i < 6:
                unlocked = D.slot_unlocked(i, p.stars)
                cd, cdm = p.cds[i], p.cd_max[i]
            else:
                unlocked = True
                cd = p.skill_cd
                cdm = p.cls_skill["cd"] * p.mods["cd_mul"] if p.cls_skill["cd"] > 0 else 1
            if not unlocked:
                sl.abbr.color = M.col(UI["text_mute"])
                M.set_text(sl.lock, f"★{D.SLOTS[i]['star']}")
                sl.cd_fill.scale_y = sl.h
                M.set_text(sl.cd_txt, "")
                sl.set_border("#334155", 0.8)
                continue
            M.set_text(sl.lock, "")
            if cd > 0:
                sl.cd_fill.scale_y = max(1e-4, sl.h * D.clamp(cd / max(cdm, 0.01), 0, 1))
                M.set_text(sl.cd_txt, f"{cd:.1f}" if cd < 3 else f"{int(math.ceil(cd))}")
                sl.abbr.color = M.col(sl.color_c, 0.12)
                sl.set_border("#334155", 0.9)
            else:
                sl.cd_fill.scale_y = 0.0001
                M.set_text(sl.cd_txt, "")
                sl.abbr.color = M.col(sl.color_c)
                active = (i == 6 and p.blocking)
                sl.set_border("#ffffff" if active else sl.color_c, 0.95)

    def _update_mode_panel(self):
        b = self.battle
        md = D.MODES[b.mode]
        M.set_text(self.mode_lbl, f"{md['name']}  ·  {D.MAPS[b.map_id]['name']}")
        if b.mode == "br":
            alive = sum(1 for x in b.birds if x.alive)
            M.set_text(self.info_lbl, f"Живых: {alive}/{len(b.birds)}   Сбито: {b.player.kills}")
            z = b.zone
            if z.phase < len(z.phases) and z.phase >= 0:
                wait, shrink, frac = z.phases[z.phase]
                left = (wait - z.t) if z.t < wait else (wait + shrink - z.t)
                tag = "Сужение" if z.shrinking else "Зона сузится через"
                M.set_text(self.info2_lbl, f"{tag}: {D.fmt_time(max(0, left))}")
            else:
                M.set_text(self.info2_lbl, "Финальная зона")
        elif b.mode == "duel":
            left = D.MODES["duel"]["sudden_death"] - b.time
            M.set_text(self.info_lbl, f"Время: {D.fmt_time(b.time)}")
            M.set_text(self.info2_lbl, f"Внезапная смерть через {D.fmt_time(max(0, left))}" if left > 0
                       else "ВНЕЗАПНАЯ СМЕРТЬ!")
        elif b.mode == "waves":
            alive = sum(1 for x in b.birds if x.alive and x is not b.player)
            M.set_text(self.info_lbl, f"Волна {b.wave}   Врагов: {alive}")
            if b.wave_pause > 0:
                M.set_text(self.info2_lbl, f"Следующая волна через {int(math.ceil(b.wave_pause))} с")
            else:
                nb = D.WAVES["boss_every"] - (b.wave % D.WAVES["boss_every"])
                M.set_text(self.info2_lbl, "БОСС!" if b.wave % D.WAVES["boss_every"] == 0 else
                           f"До босса: {nb} {D.plural_ru(nb, 'волна', 'волны', 'волн')}")
        else:
            a = sum(1 for x in b.birds if x.alive and x.team == "A")
            bb = sum(1 for x in b.birds if x.alive and x.team == "B")
            M.set_text(self.info_lbl, f"Время: {D.fmt_time(b.time)}   Сбито: {b.player.kills}")
            za = D.MODES["team"]["zone_after"] - b.time
            M.set_text(self.info2_lbl, f"Зона через {D.fmt_time(za)}" if za > 0 else "Зона сужается")
            M.set_text(self.team_lbl, f"{D.TEAM_NAMES['A']}  {a}  :  {bb}  {D.TEAM_NAMES['B']}")
            me = b.view_bird()
            if me is not None:
                M.set_text(self.zone_name, b.world.zone_name_at(me.pos.x, me.pos.z))

    def _update_minimap(self):
        b = self.battle
        k = self.mini_scale
        me = b.view_bird() or b.player
        z = b.zone
        if z is not None and z.active:
            self.mini_zone.enabled = True
            self.mini_zone.position = (z.cx * k, z.cz * k, -0.01)
            self.mini_zone.scale = (max(0.001, z.radius * k), 1, max(0.001, z.radius * k))
            self.mini_next.enabled = z.target_radius < z.radius - 0.5
            self.mini_next.position = (z.tx * k, z.tz * k, -0.011)
            self.mini_next.scale = (max(0.001, z.target_radius * k), 1, max(0.001, z.target_radius * k))
        else:
            self.mini_zone.enabled = False
            self.mini_next.enabled = False
        reveal = b.player.mods["reveal"]
        i = 0
        for o in b.birds:
            if o is me or not o.alive:
                continue
            ally = b.mode == "team" and o.team == b.player_team
            if not ally and not reveal and (o.pos - me.pos).length() > 70 and not o.boss:
                continue
            d = self.mini_dots[i]
            i += 1
            d.enabled = True
            d.position = (o.pos.x * k, o.pos.z * k, -0.02)
            d.color = M.col(UI["ally"] if ally else (UI["amber"] if o.boss else UI["enemy"]))
            d.scale = 0.011 if o.boss else 0.008
        for p in b.world.pickups:
            if i >= len(self.mini_dots):
                break
            if not p.alive or p.kind != "medkit" or (p.pos - me.pos).length() > 50:
                continue
            d = self.mini_dots[i]
            i += 1
            d.enabled = True
            d.position = (p.pos.x * k, p.pos.z * k, -0.015)
            d.color = M.col("#4ade80", 0.8)
            d.scale = 0.005
        for j in range(i, len(self.mini_dots)):
            self.mini_dots[j].enabled = False
        self.mini_player.position = (me.pos.x * k, me.pos.z * k, -0.03)
        self.mini_player.rotation_z = -(b.cam.yaw if me is b.player else me.yaw)

    def _make_board(self):
        b = self.battle
        self.board_shown = True
        rows = sorted(b.birds, key=lambda x: (-int(x.alive), -x.kills, -x.damage_dealt))[:14]
        h = 0.1 + 0.034 * len(rows)
        self.board = M.Panel(self.root, (0, 0.05), (0.8, h), alpha=0.9, z=-0.1)
        top = h / 2 - 0.03
        M.label("Птица", self.board, (-0.37, top), 0.8, UI["text_dim"])
        M.label("Сбито", self.board, (0.12, top), 0.8, UI["text_dim"], origin=(0.5, 0.5))
        M.label("Урон", self.board, (0.25, top), 0.8, UI["text_dim"], origin=(0.5, 0.5))
        M.label("Статус", self.board, (0.37, top), 0.8, UI["text_dim"], origin=(0.5, 0.5))
        for i, o in enumerate(rows):
            y = top - 0.04 - i * 0.034
            c = UI["cyan"] if o is b.player else (UI["ally"] if b.mode == "team" and o.team == b.player_team else UI["text"])
            if not o.alive:
                c = UI["text_mute"]
            M.label(f"{o.name}  ({o.display}, ур. {o.level})", self.board, (-0.37, y), 0.78, c)
            M.label(str(o.kills), self.board, (0.12, y), 0.78, c, origin=(0.5, 0.5))
            M.label(str(int(o.damage_dealt)), self.board, (0.25, y), 0.78, c, origin=(0.5, 0.5))
            M.label("в бою" if o.alive else "сбит", self.board, (0.37, y), 0.78, c, origin=(0.5, 0.5))

    def destroy(self):
        for t in self.nums:
            destroy(t)
        for f in self.feed:
            destroy(f)
        destroy(self.root)


# ═══════════════════════════════════════════════════════════════════════════
#  ПАУЗА
# ═══════════════════════════════════════════════════════════════════════════

class PauseMenu:
    def __init__(self, battle):
        self.battle = battle
        self.root = Entity(parent=camera.ui, z=-0.5)
        ar = window.aspect_ratio
        Entity(parent=self.root, model="quad", scale=(ar, 1), color=M.col("#03050c", 0.72), z=0.01)
        p = M.Panel(self.root, (0, 0.01), (0.6, 0.7), alpha=0.95)
        M.label("ПАУЗА", p, (0, 0.3), 2.0, UI["cyan"], origin=(0, 0.5), bold=True)
        md = D.MODES[battle.mode]
        M.label(f"{md['name']} · {D.MAPS[battle.map_id]['name']} · {D.DIFFICULTIES[battle.difficulty]['name']}",
                p, (0, 0.19), 0.85, UI["text_dim"], origin=(0, 0.5))
        M.Btn("ПРОДОЛЖИТЬ", p, (0, 0.1), (0.4, 0.065), accent=UI["cyan"], on_click=battle.toggle_pause, bold=True)
        self.vol = M.UISlider("Музыка", p, (-0.2, -0.0), 0.4, battle.settings.get("music", 0.6),
                              on_change=lambda v: battle.game.set_setting("music", v))
        self.sfx = M.UISlider("Звуки", p, (-0.2, -0.075), 0.4, battle.settings.get("sfx", 0.8),
                              on_change=lambda v: battle.game.set_setting("sfx", v))
        self.sens = M.UISlider("Чувствительность мыши", p, (-0.2, -0.15), 0.4, battle.settings.get("sensitivity", 1.0),
                               0.2, 3.0, on_change=lambda v: battle.game.set_setting("sensitivity", v),
                               fmt=lambda v: f"{v:.2f}")
        M.Btn("ВЫЙТИ В АНГАР", p, (0, -0.235), (0.4, 0.06), color="#2a0f1a", accent=UI["red"],
              on_click=self._confirm_quit)
        for i in range(2):
            part = D.CONTROLS[i * 5:(i + 1) * 5]
            ctrl = " · ".join(f"{k}: {v.split(' (')[0].split(' / ')[0]}" for k, v in part)
            M.label(ctrl, p, (0, -0.29 - i * 0.025), 0.5, UI["text_mute"], origin=(0, 0.5))

    def _confirm_quit(self):
        self.battle.game.modal("Выйти из боя?", "Прогресс боя будет засчитан как поражение.",
                               on_yes=self.battle.surrender, yes="ВЫЙТИ", no="ОСТАТЬСЯ")

    def destroy(self):
        destroy(self.root)


# ═══════════════════════════════════════════════════════════════════════════
#  БОЙ
# ═══════════════════════════════════════════════════════════════════════════

class Battle:
    def __init__(self, game, mode, map_id, difficulty, bird_id, progress=None):
        self.game = game
        self.save = game.save
        self.audio = game.audio
        self.settings = game.save.settings
        self.mode = mode
        self.map_id = map_id
        self.difficulty = difficulty
        self.diff = D.DIFFICULTIES[difficulty]
        self.quality = D.QUALITY_PRESETS[self.settings.get("quality", "medium")]
        self.root = Entity()
        self.time = 0.0
        self.real_time = 0.0
        self.time_scale = 1.0
        self.hitstop_t = 0.0
        self.slowmo_t = 0.0
        self.paused = False
        self.pause_menu = None
        self.ended = False
        self.end_t = 0.0
        self.result = None
        self.timers = []
        self.spectating = False
        self.spec_target = None
        self.countdown = 3.2 if mode != "waves" else 1.2
        self._count_last = 4
        self.wave = 0
        self.wave_pause = 0.0
        self.wave_spawning = False
        self.player_team = "A" if mode == "team" else ("P" if mode == "waves" else None)
        self._vis_cache = {}
        self.music_check = 0.0
        prog = progress or (lambda f, s: None)

        self.fx = M.Effects(self.quality["particles"], parent=self.root)
        self.world = W.World(map_id, self.settings.get("quality", "medium"), None, self.fx, mode,
                             progress=lambda f, s: prog(0.1 + f * 0.6, s))
        prog(0.75, "Птицы")
        self.projectiles = EN.ProjectileManager(self)
        self.birds = []
        self.brains = []
        st = self.save.bird(bird_id)
        self.player = None
        self._spawn_all(bird_id, st)
        self.zone = Zone(self, mode) if D.MODES[mode]["zone"] else None
        prog(0.9, "Интерфейс")
        self.cam = CameraRig(self)
        self.cam.yaw = self.player.yaw
        self.hud = HUD(self)
        self.cam.update(1 / 60, self.player, mouse_ok=False)
        mouse.locked = True
        mouse.visible = False
        if self.settings.get("hitboxes"):
            for b in self.birds:
                hb = M.E(M.shared_mesh("sphere_hi"), parent=b.model, scale=b.hit_r * 2 / b.model.scale_x,
                         color="#ff00ff", alpha=0.18, emissive=1.0)
                hb.y = b.r / b.model.scale_x
        # музыка
        last = self.save.last.get("battle_track", -1)
        idx = self.audio.pick_battle_track(last if isinstance(last, int) else -1)
        self.save.set_last(battle_track=idx)
        self.audio.play_music(f"battle{idx}")
        self.audio.set_intensity(0.0)
        M.set_text(self.hud.track_lbl, f"Трек: {self.audio.battle_track_name()}")
        prog(1.0, "В бой!")
        if mode == "waves":
            self.wave_pause = 2.0
        self.hud.announce(D.MODES[mode]["name"].upper(), D.MAPS[map_id]["name"], UI["cyan"], 2.6)

    # ── создание птиц ────────────────────────────────────────────────────
    def _make_bird(self, bird_id, level, stars, evolved, skin, name, team, is_player, pos, yaw=None, **kw):
        if yaw is None:
            yaw = EN.yaw_of(Vec3(-pos.x, 0, -pos.z)) if (pos.x or pos.z) else random.uniform(0, 360)
        b = EN.Bird(self, bird_id, level, stars, evolved, skin, name, team, is_player, pos=pos, yaw=yaw, **kw)
        self.birds.append(b)
        if not is_player:
            br = AI.BotBrain(self, b, self.difficulty)
            b.brain = br
            self.brains.append(br)
        return b

    def _bot_mods(self):
        return {"hp_mul": self.diff["bot_hp"], "dmg_mul": self.diff["bot_dmg"]}

    def _spawn_all(self, bird_id, st):
        mode = self.mode
        w = self.world
        lvl, stars, evo, skin = st["level"], st["stars"], st["evolved"], st["skin"]
        pname = "Вы"
        if mode == "team":
            pa = w.spawn_points(5, "team", "A")
            pb = w.spawn_points(5, "team", "B")
            self.player = self._make_bird(bird_id, lvl, stars, evo, skin, pname, "A", True, pa[0], yaw=180)
            names = D.bot_names(9)
            used = {bird_id}
            for i in range(1, 5):
                lo = D.bot_loadout(lvl, stars, self.difficulty, exclude=used)
                used.add(lo["bird"])
                self._make_bird(lo["bird"], lo["level"], lo["stars"], False, 0, names[i], "A", False, pa[i], yaw=180,
                                hp_mul=1.0, dmg_mul=1.0)
            for i in range(5):
                lo = D.bot_loadout(lvl, stars, self.difficulty)
                self._make_bird(lo["bird"], lo["level"], lo["stars"], False, 0, names[4 + i], "B", False, pb[i], yaw=0,
                                **self._bot_mods_kw())
        elif mode == "waves":
            p = w.spawn_points(1, "waves")[0]
            self.player = self._make_bird(bird_id, lvl, stars, evo, skin, pname, "P", True, p)
        else:
            n = D.MODES[mode]["players"]
            pts = w.spawn_points(n, mode)
            self.player = self._make_bird(bird_id, lvl, stars, evo, skin, pname, None, True, pts[0])
            names = D.bot_names(n)
            for i in range(1, n):
                lo = D.bot_loadout(lvl, stars, self.difficulty)
                self._make_bird(lo["bird"], lo["level"], lo["stars"], False, 0, names[i], None, False, pts[i],
                                **self._bot_mods_kw())

    def _bot_mods_kw(self):
        return {"hp_mul": self.diff["bot_hp"], "dmg_mul": self.diff["bot_dmg"]}

    def _spawn_wave(self):
        self.wave += 1
        comp = D.wave_composition(self.wave)
        pts = self.world.spawn_points(len(comp), "waves_enemy")
        names = D.bot_names(len(comp))
        boss = None
        for i, c in enumerate(comp):
            nm = ("БОСС " + D.bird_display_name(c["bird"])) if c["boss"] else names[i]
            b = self._make_bird(c["bird"], c["level"], c["stars"], False, 0, nm, "E", False, pts[i],
                                hp_mul=c["hp_mul"] * self.diff["bot_hp"], dmg_mul=c["dmg_mul"] * self.diff["bot_dmg"],
                                size_mul=c["size_mul"], boss=c["boss"])
            if b.boss:
                boss = b
            self.fx.ring(b.pos, 3.0, UI["enemy"], 0.8)
        if boss is not None:
            self.hud.announce(f"ВОЛНА {self.wave} — БОСС!", boss.display, UI["amber"], 3.0)
            self.sfx("boss", 1.0)
            self.audio.set_climax(True)
        else:
            self.hud.announce(f"ВОЛНА {self.wave}", f"Врагов: {len(comp)}", UI["cyan"], 2.0)
            self.sfx("spawn", 0.9)
            self.audio.set_climax(False)

    # ── союзники и враги ──────────────────────────────────────────────────
    def enemies_of(self, b):
        out = []
        if self.mode in ("team", "waves"):
            for o in self.birds:
                if o.alive and o is not b and o.team != b.team:
                    out.append(o)
        else:
            for o in self.birds:
                if o.alive and o is not b:
                    out.append(o)
        return out

    def allies_of(self, b, include_self=True):
        if self.mode in ("team", "waves"):
            return [o for o in self.birds if o.alive and o.team == b.team and (include_self or o is not b)]
        return [b] if include_self and b.alive else []

    def attackers_of(self, target, exclude=None):
        n = 0
        for br in self.brains:
            if br.bird is exclude or not br.bird.alive:
                continue
            if br.target is target and br.mode == "fight":
                n += 1
        return n

    def view_bird(self):
        if self.spectating and self.spec_target is not None:
            return self.spec_target
        return self.player

    def can_see(self, b):
        c = self._vis_cache.get(id(b))
        now = self.real_time
        if c is not None and now - c[0] < 0.3:
            return c[1]
        vis = self.world.line_clear(camera.world_position, b.center(), 2.0) or self.player.mods["reveal"]
        self._vis_cache[id(b)] = (now, vis)
        return vis

    # ── звук ─────────────────────────────────────────────────────────────
    def sfx(self, name, vol=1.0, pitch=1.0):
        self.audio.play(name, vol, pitch)

    def sfx_at(self, name, pos, vol=1.0, pitch=1.0):
        d = (Vec3(pos) - camera.world_position).length()
        k = D.clamp(1.0 - d / 70.0, 0.0, 1.0)
        if k <= 0.02:
            return
        self.audio.play(name, vol * (0.25 + 0.75 * k), pitch)

    # ── таймеры, хитстоп, тряска ─────────────────────────────────────────
    def schedule(self, delay, fn):
        self.timers.append([self.time + delay, fn])

    def hitstop(self, t, a=None, b=None):
        if a is self.player or b is self.player:
            self.hitstop_t = max(self.hitstop_t, t)

    def shake_at(self, pos, amount):
        d = (Vec3(pos) - self.view_bird().pos).length()
        k = D.clamp(1.0 - d / 30.0, 0.0, 1.0)
        if k > 0:
            self.cam.shake(amount * k)

    def explode(self, owner, pos, radius, dmg, color, element=None, ab=None, knock=6.0):
        A.aoe_hit(self, owner, pos, radius, dmg, color, ab, element, knock)
        self.fx.burst(pos, color, 20, 10, 0.6, 0.3)
        self.shake_at(pos, 0.3)

    # ── ящики ────────────────────────────────────────────────────────────
    def hit_breakable(self, br, dmg, owner):
        if not br.alive:
            return
        self.fx.burst(br.center(), br.cfg["color"], 4, 4, 0.3, 0.15)
        if br.hit(dmg):
            self.fx.shards(br.center(), br.cfg["color"], 14, 0.3)
            if br.kind == "tv":
                self.fx.burst(br.center(), "#38bdf8", 10, 6, 0.4, 0.12, gravity=-6)
            self.sfx_at("break", br.center(), 1.0)
            drop = self.world.roll_drop(br.kind)
            if drop:
                self.world.drop_pickup(drop, br.pos)
        else:
            self.sfx_at("hit", br.center(), 0.5, pitch=0.8)

    def hit_breakables_in(self, center, radius, dmg, owner):
        for br in self.world.breakables:
            if br.alive and (br.center() - center).length() <= radius + br.radius:
                self.hit_breakable(br, dmg, owner)

    def melee_breakables(self, owner, origin, direction, rng, arc, dmg):
        d = direction.normalized()
        half = math.cos(math.radians(arc / 2.0))
        for br in self.world.breakables:
            if not br.alive:
                continue
            to = br.center() - origin
            dist = to.length()
            if dist > rng + br.radius:
                continue
            if dist > 1.2 and to.normalized().dot(d) < half:
                continue
            self.hit_breakable(br, dmg, owner)
            break

    # ── события боя ──────────────────────────────────────────────────────
    def on_damage(self, src, tgt, amount, kind, show, crit):
        if amount <= 0:
            return
        me = self.player
        if show and (src is me or tgt is me or (self.spectating and (src is self.spec_target or tgt is self.spec_target))):
            if tgt is me:
                col = "#ff6b6b"
            elif kind == "dot":
                col = "#a3e635"
            elif crit:
                col = UI["amber"]
            else:
                col = "#ffffff"
            self.hud.damage_number(tgt.center() + Vec3(0, tgt.hit_r, 0), amount, col, crit, tgt.boss)
        if src is me and tgt is not me:
            self.hud.hit_marker(False)
            if kind != "dot":
                self.sfx("hit", 0.5, 1.1)
        if tgt is me:
            if kind != "dot":
                self.cam.shake(D.COMBAT["shake_hit"] * D.clamp(amount / (me.max_hp * 0.1), 0.4, 1.5))
                self.sfx("hurt", 0.7)
        if kind == "hit" and random.random() < 0.6:
            self.fx.feathers(tgt.center(), tgt.model.cols["wing"], 3)

    def on_heal(self, src, tgt, amount):
        if tgt is self.player or src is self.player:
            self.hud.damage_number(tgt.center() + Vec3(0, tgt.hit_r, 0), amount, "#4ade80")

    def on_immune(self, tgt):
        pass

    def on_shield_hit(self, tgt, amount):
        self.fx.sphere(tgt.center(), tgt.hit_r * 1.3, UI["shield"], 0.2, 0.3)
        if tgt is self.player:
            self.sfx("shield", 0.4)

    def on_revive(self, b):
        self.fx.burst(b.center(), "#fde68a", 30, 8, 1.0, 0.3, gravity=2)
        self.fx.ring(b.pos, 4.0, "#fde68a", 0.8)
        self.sfx_at("evolve", b.pos, 0.9)
        if b is self.player:
            self.hud.announce("ВТОРОЕ ДЫХАНИЕ!", "Пассивка спасла вас", UI["amber"], 2.0)

    def on_kill(self, killer, victim):
        me = self.player
        if killer is not None and killer is not victim and killer.alive:
            killer.kills += 1
        self.hud.add_feed(killer, victim)
        self.fx.feathers(victim.center(), victim.model.cols["wing"], 14)
        self.fx.burst(victim.center(), victim.model.cols["body"], 18, 9, 0.8, 0.28)
        self.sfx_at("death", victim.pos, 0.9)
        if killer is me and victim is not me:
            self.hud.hit_marker(True)
            self.sfx("kill", 1.0)
            self.cam.shake(D.COMBAT["shake_kill"])
            self.hitstop_t = max(self.hitstop_t, D.COMBAT["hitstop_kill"])
            self.hud.announce("СБИТ!", victim.name, UI["red"], 1.4)
        if victim is me:
            self.cam.shake(0.6)
            self.audio.set_heartbeat(False)
        # место в баттл-рояле
        if self.mode in ("br", "duel"):
            alive = sum(1 for b in self.birds if b.alive)
            victim.place = alive + 1
        self._check_end(victim)

    def on_ability(self, b, i, ab_type):
        if b is self.player and D.is_hyper(ab_type):
            self.hud.flash(D.ABILITIES[ab_type]["color"], 0.3)
            self.cam.shake(0.35)

    def on_skill(self, b):
        pass

    def on_dash(self, b):
        if b is self.player:
            self.cam.shake(0.12)

    def on_land(self, b, kind):
        if b is self.player:
            self.fx.burst(b.pos, "#e5e7eb", 5, 2, 0.4, 0.15, gravity=-2)

    def on_zone_phase(self, phase):
        if self.mode == "duel":
            self.hud.announce(M.T(D.SUDDEN_DEATH_TEXT), "", UI["red"], 3.0)
            self.sfx("warn", 1.0)
        elif phase >= 0:
            if phase == 0 and self.mode == "team":
                self.hud.announce("ЗОНА ПОШЛА!", "Красная зона сужается", UI["red"], 2.4)
            self.sfx("zone", 0.8)

    def on_zone_shrink(self, phase):
        self.sfx("warn", 0.7)
        if phase >= D.ZONE["final_phase_from"]:
            self.hud.announce("ФИНАЛЬНАЯ ЗОНА", "", UI["red"], 2.0)

    # ── конец боя ────────────────────────────────────────────────────────
    def _check_end(self, victim):
        if self.ended:
            return
        me = self.player
        mode = self.mode
        if mode == "waves":
            if not me.alive:
                self._finish(False, "СБИТЫ!", f"Продержались {max(0, self.wave - 1)} "
                             f"{D.plural_ru(max(0, self.wave - 1), 'волну', 'волны', 'волн')}")
            return
        if mode == "team":
            a = sum(1 for b in self.birds if b.alive and b.team == "A")
            bb = sum(1 for b in self.birds if b.alive and b.team == "B")
            if bb == 0:
                self._finish(True, "ПОБЕДА!", f"{D.TEAM_NAMES['A']} забрали Миражск", slowmo=victim is not None)
            elif a == 0:
                self._finish(False, "ПОРАЖЕНИЕ", f"{D.TEAM_NAMES['B']} оказались сильнее")
            elif not me.alive and not self.spectating:
                self._start_spectate()
            return
        alive = [b for b in self.birds if b.alive]
        if not me.alive:
            place = me.place or (len(alive) + 1)
            title = "СБИТЫ!" if mode == "br" else "ПОРАЖЕНИЕ"
            self._finish(False, title, f"Место #{place} из {len(self.birds)}" if mode == "br" else "Соперник победил")
        elif len(alive) == 1:
            me.place = 1
            self._finish(True, "ПОБЕДА!", "Последняя птица в небе" if mode == "br" else "Дуэль выиграна",
                         slowmo=True)

    def _start_spectate(self):
        allies = [b for b in self.birds if b.alive and b.team == self.player_team and b is not self.player]
        if not allies:
            return
        self.spectating = True
        self.spec_target = allies[0]
        self.hud.announce("ВЫ СБИТЫ", "Следите за союзниками — ПРОБЕЛ: следующий", UI["red"], 3.0)

    def _next_spectate(self):
        allies = [b for b in self.birds if b.alive and b.team == self.player_team and b is not self.player]
        if not allies:
            return
        if self.spec_target in allies:
            i = (allies.index(self.spec_target) + 1) % len(allies)
        else:
            i = 0
        self.spec_target = allies[i]
        self.cam.yaw = self.spec_target.yaw
        self.sfx("click", 0.6)

    def _finish(self, won, title, sub, slowmo=False):
        if self.ended:
            return
        self.ended = True
        self.end_t = 2.8 if not slowmo else 3.4
        if slowmo:
            self.slowmo_t = D.COMBAT["final_slowmo_time"]
        me = self.player
        self.hud.announce(title, sub, UI["green"] if won else UI["red"], self.end_t + 1)
        self.audio.set_heartbeat(False)
        self.audio.duck_music(0.3, 3.0)
        self.sfx("victory" if won else "defeat", 1.0)
        mode = self.mode
        total = len(self.birds)
        place = 1 if won else (me.place or total)
        if mode == "team":
            place = 1 if won else 2
            total = 2
        if mode == "duel":
            total = 2
        wave = max(0, self.wave - (0 if won else 1)) if mode == "waves" else 0
        rewards = D.battle_rewards(mode, self.difficulty, place, total, me.kills, me.damage_dealt, won,
                                   wave, me.picked_feathers, me.mods)
        self.result = {
            "bird": me.id, "mode": mode, "map": self.map_id, "difficulty": self.difficulty,
            "won": won, "place": place, "total": total, "kills": me.kills, "damage": int(me.damage_dealt),
            "wave": wave, "rewards": rewards, "died": not me.alive, "duration": self.time,
            "title": title, "sub": sub, "hints": self._hints(won),
            "picked": me.picked_feathers,
        }

    def _hints(self, won):
        me = self.player
        out = []
        if not me.alive and me.last_attacker is None and self.zone is not None:
            out.append("Вас сожгла красная зона — 200 урона в секунду. Следите за миникартой.")
        if me.kills == 0 and me.damage_dealt < 100:
            out.append("Используйте способности (ПКМ, Q, E, R, F) — они бьют сильнее клевка.")
        if me.stars < 3:
            out.append("Звёзды открывают новые слоты способностей — загляните в «Прокачку».")
        if me.cls == "tank":
            out.append("Танк: держите C в ближнем бою — блок режет 65% урона.")
        if me.cls == "healer":
            out.append("Лекарь: C лечит вас и союзников рядом на 22% здоровья.")
        if not out:
            out.append("Отличный бой! Попробуйте сложность выше — награды больше.")
        return out[:3]

    def surrender(self):
        if self.ended:
            self.game.end_battle(self.result)
            return
        me = self.player
        if me.alive:
            me.hp = 0
            me.alive = False
            me.place = sum(1 for b in self.birds if b.alive) + 1
        self.ended = True
        mode = self.mode
        total = 2 if mode in ("team", "duel") else len(self.birds)
        place = total if mode != "br" else me.place
        rewards = D.battle_rewards(mode, self.difficulty, place, total, me.kills, me.damage_dealt, False,
                                   max(0, self.wave - 1) if mode == "waves" else 0, me.picked_feathers, me.mods)
        rewards = {"feathers": rewards["feathers"] // 2, "xp": rewards["xp"] // 2, "sp": rewards["sp"] // 2,
                   "breakdown": rewards["breakdown"] + [("Досрочный выход", "×0.5")]}
        self.result = {
            "bird": me.id, "mode": mode, "map": self.map_id, "difficulty": self.difficulty,
            "won": False, "place": place, "total": total, "kills": me.kills, "damage": int(me.damage_dealt),
            "wave": max(0, self.wave - 1) if mode == "waves" else 0, "rewards": rewards, "died": True,
            "duration": self.time, "title": "ВЫХОД ИЗ БОЯ", "sub": "Награда уменьшена вдвое",
            "hints": ["Не сдавайтесь — даже поражение приносит перья и опыт."], "picked": me.picked_feathers,
        }
        self.paused = False
        self.game.end_battle(self.result)

    # ── пауза и ввод ─────────────────────────────────────────────────────
    def toggle_pause(self):
        if self.ended:
            return
        self.paused = not self.paused
        if self.paused:
            self.pause_menu = PauseMenu(self)
            mouse.locked = False
            mouse.visible = True
            self.audio.duck_music(0.4, 0.2)
        else:
            if self.pause_menu:
                self.pause_menu.destroy()
                self.pause_menu = None
            mouse.locked = True
            mouse.visible = False

    def input(self, key):
        key = norm_key(key)
        if key in ("escape", "p"):
            if self.game.modal_open():
                return
            self.toggle_pause()
            return
        if self.paused or self.ended:
            return
        if key == "scroll up":
            self.cam.zoom = max(0.6, self.cam.zoom - 0.08)
        elif key == "scroll down":
            self.cam.zoom = min(1.6, self.cam.zoom + 0.08)
        me = self.player
        if self.spectating:
            if key == "space":
                self._next_spectate()
            return
        if not me.alive or self.countdown > 0:
            return
        for i, sl in enumerate(D.SLOTS):
            if key == sl["input"]:
                if not D.slot_unlocked(i, me.stars):
                    self.hud.announce("", f"Слот {sl['label']} откроется на ★{sl['star']}", UI["text_dim"], 1.2)
                    self.sfx("error", 0.5)
                elif not A.use_slot(self, me, i) and me.cds[i] > 0 and i > 0:
                    self.sfx("error", 0.3)
                return
        if key == "c" and not me.cls_skill.get("hold"):
            if not A.use_skill(self, me) and me.skill_cd > 0:
                self.sfx("error", 0.3)

    def _player_controls(self, dt):
        me = self.player
        it = me.intent
        frozen = self.countdown > 0 or self.ended or not me.alive
        if frozen:
            it.fwd = 0.6 if me.flies and self.countdown > 0 else 0.0
            it.strafe = 0.0
            it.up = it.down = it.sprint = it.block = False
        else:
            it.fwd = (1.0 if held("w") else 0.0) - (1.0 if held("s") else 0.0)
            it.strafe = (1.0 if held("d") else 0.0) - (1.0 if held("a") else 0.0)
            it.up = bool(held_keys["space"])
            it.down = bool(held_keys["left control"] or held_keys["control"] or held_keys["right control"])
            it.sprint = bool(held_keys["shift"] or held_keys["left shift"])
            it.block = bool(held("c")) and me.cls_skill.get("hold", False)
            if held_keys["left mouse"] and me.slot_ready(0):
                A.use_slot(self, me, 0)
        yaw, pitch = self.cam.aim(me)
        it.yaw = yaw
        it.pitch = pitch

    # ── кадр ─────────────────────────────────────────────────────────────
    def update(self, rdt):
        rdt = min(rdt, 0.05)
        self.real_time += rdt
        if self.paused:
            return
        # хитстоп и слоумо
        ts = 1.0
        if self.hitstop_t > 0:
            self.hitstop_t -= rdt
            ts = 0.06
        if self.slowmo_t > 0:
            self.slowmo_t -= rdt
            ts = min(ts, D.COMBAT["final_slowmo"])
        dt = rdt * ts
        self.time += dt
        # отсчёт
        if self.countdown > 0:
            self.countdown -= rdt
            n = int(math.ceil(self.countdown))
            if n != self._count_last and n >= 0:
                self._count_last = n
                if n > 0:
                    self.hud.announce(str(n), "", UI["amber"], 0.9)
                    self.sfx("countdown", 0.9)
                else:
                    self.hud.announce("ВПЕРЁД!", "", UI["green"], 1.0)
                    self.sfx("go", 1.0)
        # волны
        if self.mode == "waves" and not self.ended:
            self._update_waves(rdt)
        # управление
        self._player_controls(dt)
        if self.countdown <= 0 or True:
            for br in self.brains:
                if self.countdown > 0:
                    br.bird.intent.fwd = 0.6 if br.bird.flies else 0.0
                    br.bird.intent.up = False
                    continue
                br.update(dt)
        # таймеры
        if self.timers:
            due = [t for t in self.timers if t[0] <= self.time]
            if due:
                self.timers = [t for t in self.timers if t[0] > self.time]
                for _, fn in due:
                    try:
                        fn()
                    except Exception as e:
                        print("timer error:", e)
        # птицы
        for b in self.birds:
            b.update(dt)
        self._separate()
        self._pickups()
        self.projectiles.update(dt)
        if self.zone is not None:
            self.zone.update(dt)
            self._zone_damage(dt)
        self.world.update(dt, camera.world_position)
        self.fx.step(dt)
        # камера
        follow = self.view_bird()
        if self.spectating and (self.spec_target is None or not self.spec_target.alive):
            self._next_spectate()
            follow = self.view_bird()
        self.cam.update(rdt, follow, mouse_ok=True)
        for b in self.birds:
            b._update_plate(camera.world_position)
        self.hud.update(dt, rdt)
        self._music(rdt)
        # конец
        if self.ended:
            self.end_t -= rdt
            if self.end_t <= 0:
                self.game.end_battle(self.result)

    def _update_waves(self, rdt):
        enemies = [b for b in self.birds if b.alive and b.team == "E"]
        if self.wave_pause > 0:
            self.wave_pause -= rdt
            if self.wave_pause <= 0:
                self._spawn_wave()
            return
        if not enemies and self.wave > 0:
            me = self.player
            me.heal(me.max_hp * D.WAVES["heal_between"], me)
            self.wave_pause = D.WAVES["pause"]
            self.hud.announce(f"ВОЛНА {self.wave} ОТБИТА!", f"+{int(D.WAVES['heal_between'] * 100)}% здоровья",
                              UI["green"], 2.4)
            self.sfx("fanfare", 0.8)
            self.audio.set_climax(False)
            # убрать тела прошлых волн
            for b in [x for x in self.birds if not x.alive and x.team == "E" and x.death_t > 3]:
                b.destroy()
                self.birds.remove(b)
                if b.brain in self.brains:
                    self.brains.remove(b.brain)

    def _separate(self):
        bs = [b for b in self.birds if b.alive]
        n = len(bs)
        for i in range(n):
            a = bs[i]
            for j in range(i + 1, n):
                c = bs[j]
                d = a.pos - c.pos
                rr = a.r + c.r
                if abs(d.x) > rr or abs(d.y) > rr * 2 or abs(d.z) > rr:
                    continue
                L = d.length()
                if 1e-4 < L < rr:
                    push = d / L * ((rr - L) * 0.5)
                    a.pos += push
                    c.pos -= push

    def _pickups(self):
        for p in self.world.pickups:
            if not p.alive:
                continue
            for b in self.birds:
                if not b.alive:
                    continue
                if (b.center() - p.pos).length() < 1.9 * max(1.0, b.size):
                    kind = p.kind
                    cfg = p.cfg
                    if kind == "medkit" and b.hp >= b.max_hp * 0.98 and not b.is_player:
                        continue
                    p.collect()
                    if kind == "feather":
                        if b.is_player:
                            b.picked_feathers += cfg["amount"]
                            self.hud.damage_number(b.center() + Vec3(0, 1.2, 0), cfg["amount"], UI["amber"])
                    elif kind == "medkit":
                        b.heal(b.max_hp * cfg["heal_pct"] * b.mods["pickup_heal_mul"], b)
                    elif kind == "stamina":
                        b.stamina = D.STAMINA["max"]
                    elif kind == "shield":
                        b.add_shield(b.max_hp * cfg["shield_pct"], cfg["dur"])
                    self.fx.burst(p.pos, cfg["color"], 10, 4, 0.5, 0.18, gravity=2)
                    if b.is_player:
                        self.sfx("pickup" if kind != "feather" else "coin", 0.9)
                    break

    def _zone_damage(self, dt):
        z = self.zone
        if not z.active or (z.phase < 0 and z.wait_before > 0):
            return
        for b in self.birds:
            if b.alive and z.dist_out(b.pos.x, b.pos.z) > 0:
                b.status.pop("iframe", None)
                b.take_damage(D.ZONE["dps"] * dt, None, "zone", show=False)
                if b is self.player and random.random() < 0.15:
                    self.fx.burst(b.center(), "#ff5a1f", 2, 2, 0.4, 0.15, gravity=3)
        if self.player.alive and z.dist_out(self.player.pos.x, self.player.pos.z) > 0:
            self._zone_tick = getattr(self, "_zone_tick", 0.0) + dt
            if self._zone_tick > 0.4:
                self._zone_tick = 0.0
                self.hud.damage_number(self.player.center() + Vec3(0, 1, 0), D.ZONE["dps"] * 0.4, "#ff5a1f")

    def _music(self, rdt):
        self.music_check -= rdt
        me = self.player
        if self.music_check > 0:
            return
        self.music_check = 0.4
        near = 0
        for b in self.enemies_of(me) if me.alive else []:
            d = (b.pos - me.pos).length()
            if d < 40:
                near += 1 if d > 15 else 2
        x = min(1.0, near * 0.14)
        if me.alive:
            f = me.hp / me.max_hp
            if f < 0.5:
                x += 0.2
            if f < D.COMBAT["low_hp"]:
                x += 0.25
        if self.mode == "br":
            alive = sum(1 for b in self.birds if b.alive)
            x += (1 - alive / len(self.birds)) * 0.5
        if self.mode == "waves":
            x += min(0.4, self.wave * 0.03)
        if self.mode == "team":
            x += min(0.4, self.time / 300.0)
        if self.zone is not None and self.zone.active:
            x += 0.08 * max(0, self.zone.phase)
        self.audio.set_intensity(x)
        climax = False
        if self.zone is not None and self.zone.final:
            climax = True
        if self.mode in ("br",) and sum(1 for b in self.birds if b.alive) <= 2:
            climax = True
        if self.mode == "waves" and self.wave % D.WAVES["boss_every"] == 0 and \
                any(b.boss and b.alive for b in self.birds):
            climax = True
        if self.mode == "team":
            a = sum(1 for b in self.birds if b.alive and b.team == "A")
            bb = sum(1 for b in self.birds if b.alive and b.team == "B")
            climax = climax or (a <= 1 or bb <= 1)
        self.audio.set_climax(climax)
        self.audio.set_heartbeat(me.alive and me.hp / me.max_hp < D.COMBAT["low_hp"] and not self.ended)

    # ── очистка ──────────────────────────────────────────────────────────
    def destroy(self):
        self.audio.set_heartbeat(False)
        self.audio.set_climax(False)
        if self.pause_menu:
            self.pause_menu.destroy()
        self.hud.destroy()
        self.projectiles.clear()
        for b in self.birds:
            b.destroy()
        self.birds = []
        self.brains = []
        if self.zone is not None:
            self.zone.destroy()
        self.fx.clear()
        self.world.destroy()
        destroy(self.root)
        mouse.locked = False
        mouse.visible = True
        camera.fov = 70
        camera.rotation_z = 0
