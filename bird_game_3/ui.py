# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.10 — ui.py
Экраны: загрузка, главное меню (жест админки на логотипе), ангар (3D-подиум,
орбита, карточки с превью, фильтры/сортировка/поиск, панели способностей,
скинов и эволюции, прокачка), магазин на живой ферме (яйца в гнезде, пити,
кинематик вылупления, предметы), экран «Играть» (категории, под-режимы,
постеры карт, Hyper Bird, звания/Эло, поиск матча), итоги, настройки с
вкладками и тонкой графикой, админ-панель, тосты, модальные подтверждения.
Каждый экран умеет пересобраться под новый размер окна с сохранением состояния.
"""

import math
import random
import time

import numpy as np

from ursina import Entity, Vec3, Color, Text, camera, scene, mouse, held_keys, window, destroy, Texture

import data as D
import models as M

UI = D.UI


def ar():
    return window.aspect_ratio


def ease_out_back(t):
    t = D.clamp(t, 0.0, 1.0)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def smooth(t):
    t = D.clamp(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def fullscreen_rect(parent, color, alpha, z=0.0, collider=False):
    # с запасом по ширине: пока окно тянут мышью, фон не «отстаёт» от краёв
    e = Entity(parent=parent, model="quad", scale=(max(ar() * 1.02, 4.0), 1.02), color=M.col(color, alpha), z=z)
    if collider:
        e.collider = "box"
    return e


def wrap(text, width_chars):
    words = M.T(text).split(" ")
    lines, cur = [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width_chars and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════
#  ЖИВАЯ ФЕРМА — фон магазина
# ═══════════════════════════════════════════════════════════════════════════

def _chicken_mesh(body="#f8f5ee", rng=None):
    mb = M.MeshBuilder()
    mb.add("sphere", (0, 0.34, 0), (0.42, 0.36, 0.52), color=body)
    mb.add("wedge", (0, 0.36, -0.28), (0.26, 0.3, 0.2), (-60, 0, 0), color=D.shade(body, -0.08))
    mb.add("sphere", (0, 0.62, 0.2), (0.22, 0.24, 0.22), color=body)
    mb.add("box", (0, 0.77, 0.2), (0.04, 0.09, 0.14), color="#dc2626")
    mb.add("box", (0, 0.55, 0.3), (0.04, 0.07, 0.04), color="#dc2626")
    mb.add("cone", (0, 0.62, 0.3), (0.07, 0.1, 0.06), (90, 0, 0), color="#f59e0b")
    for sx in (-1, 1):
        mb.add("sphere", (sx * 0.085, 0.66, 0.27), (0.035, 0.035, 0.035), color="#111111")
        mb.add("cyl", (sx * 0.08, 0.0, 0.0), (0.035, 0.2, 0.035), color="#f59e0b")
        mb.add("box", (sx * 0.08, 0.01, 0.05), (0.08, 0.02, 0.12), color="#f59e0b")
        mb.add("sphere", (sx * 0.2, 0.36, -0.02), (0.07, 0.22, 0.34), color=D.shade(body, -0.05))
    return mb.build()


def _cow_parts():
    body = M.MeshBuilder()
    body.add("box", (0, 1.25, 0), (1.1, 0.95, 2.1), color="#f5f5f4")
    for (x, y, z, sx, sy, sz) in ((0.56, 1.35, 0.3, 0.02, 0.5, 0.6), (-0.56, 1.2, -0.4, 0.02, 0.45, 0.7),
                                  (0.2, 1.73, -0.5, 0.5, 0.02, 0.5), (-0.56, 1.45, 0.55, 0.02, 0.3, 0.3),
                                  (0.56, 1.1, -0.6, 0.02, 0.3, 0.4)):
        body.add("box", (x, y, z), (sx, sy, sz), color="#1c1917")
    for lx in (-0.38, 0.38):
        for lz in (-0.8, 0.8):
            body.add("box", (lx, 0.4, lz), (0.2, 0.8, 0.2), color="#e7e5e4")
            body.add("box", (lx, 0.05, lz), (0.22, 0.1, 0.22), color="#292524")
    body.add("sphere", (0, 0.8, -0.45), (0.4, 0.22, 0.4), color="#f9a8d4")
    head = M.MeshBuilder()
    head.add("box", (0, 0.0, 0.32), (0.5, 0.5, 0.6), color="#f5f5f4")
    head.add("box", (0, -0.12, 0.64), (0.44, 0.3, 0.16), color="#fbcfe8")
    head.add("box", (0.12, 0.12, 0.46), (0.2, 0.18, 0.02), color="#1c1917")
    for sx in (-1, 1):
        head.add("sphere", (sx * 0.2, 0.08, 0.58), (0.06, 0.06, 0.06), color="#111111")
        head.add("cone", (sx * 0.2, 0.22, 0.25), (0.07, 0.22, 0.07), (0, 0, -sx * 35), color="#e7e5e4")
        head.add("box", (sx * 0.34, 0.12, 0.2), (0.2, 0.07, 0.12), color="#f5f5f4")
    tail = M.MeshBuilder()
    tail.add("box", (0, -0.35, 0), (0.05, 0.7, 0.05), color="#f5f5f4")
    tail.add("box", (0, -0.75, 0), (0.1, 0.16, 0.1), color="#1c1917")
    return body.build(), head.build(), tail.build()


class FarmAnimal:
    """Курица: бродит по двору, клюёт и иногда хлопает крыльями."""

    def __init__(self, parent, pos, rng, area):
        self.e = M.E(_chicken_mesh(rng.choice(["#f8f5ee", "#f8f5ee", "#b45309", "#fde68a"])), parent=parent,
                     pos=pos, scale=rng.uniform(0.8, 1.0))
        self.e.rotation_y = rng.uniform(0, 360)
        self.rng = rng
        self.area = area
        self.state = "idle"
        self.t = rng.uniform(0.5, 2.0)
        self.peck_t = 0.0
        self.target = None

    def update(self, dt):
        self.t -= dt
        e = self.e
        if self.state == "walk" and self.target is not None:
            dx, dz = self.target[0] - e.x, self.target[1] - e.z
            d = math.hypot(dx, dz)
            want = math.degrees(math.atan2(dx, dz))
            diff = (want - e.rotation_y + 180) % 360 - 180
            e.rotation_y += D.clamp(diff, -240 * dt, 240 * dt)
            if abs(diff) < 40:
                step = min(d, 0.9 * dt)
                e.x += math.sin(math.radians(e.rotation_y)) * step
                e.z += math.cos(math.radians(e.rotation_y)) * step
            e.rotation_x = 0
            e.y = abs(math.sin(time.time() * 14)) * 0.03
            if d < 0.1 or self.t <= 0:
                self.state, self.t = "idle", self.rng.uniform(0.4, 1.6)
        elif self.state == "peck":
            self.peck_t += dt
            k = math.sin(min(1.0, self.peck_t / 0.5) * math.pi * 3)
            e.rotation_x = max(0.0, k) * 38
            if self.peck_t >= 0.5:
                self.state, self.t = "idle", self.rng.uniform(0.3, 1.2)
                e.rotation_x = 0
        else:
            e.y = 0
            if self.t <= 0:
                r = self.rng.random()
                if r < 0.45:
                    self.state, self.peck_t = "peck", 0.0
                else:
                    x0, z0, x1, z1 = self.area
                    self.target = (self.rng.uniform(x0, x1), self.rng.uniform(z0, z1))
                    self.state, self.t = "walk", 6.0


def build_farm(parent):
    """Ферма: небо, луг, сенная площадка под гнездом, амбар, мельница, силос, заборы,
    деревья, тюки сена, грядки, облака + курицы и корова. Статика — одним мешем."""
    rng = random.Random(4242)
    root = Entity(parent=parent, y=-0.75)
    sky = M.build_sky(parent, top="#3b8fd9", bottom="#d8edf8", horizon="#eef7fc", radius=400)
    mb = M.MeshBuilder()
    # земля и площадка
    mb.add("disc", (0, 0, 0), (360, 1, 360), color="#6aa83f")
    for _ in range(60):
        x, z = rng.uniform(-90, 90), rng.uniform(-110, 20)
        s = rng.uniform(4, 14)
        mb.add("disc", (x, 0.01, z), (s, 1, s * rng.uniform(0.5, 1.0)),
               color=rng.choice(["#5d9a35", "#78b548", "#629f3a", "#83bd52"]))
    mb.add("disc", (0, 0.02, 0), (9.5, 1, 9.5), color="#9c7a4c")
    mb.add("disc", (0, 0.03, 0), (8.0, 1, 8.0), color="#b08b57")
    mb.add("box", (1.5, 0.03, -14), (2.6, 0.02, 20), (0, -12, 0), color="#a8865a")
    mb.add("cyl12", (0, 0, 0), (3.4, 0.58, 3.4), color="#d6b04a")
    mb.add("cyl12", (0, 0.58, 0), (3.1, 0.06, 3.1), color="#e5c463")
    for i in range(70):
        a = rng.uniform(0, math.tau)
        r = rng.uniform(0.2, 1.65)
        p = np.array([math.cos(a) * r, 0.62, math.sin(a) * r])
        d = np.array([rng.uniform(-1, 1), rng.uniform(-0.1, 0.25), rng.uniform(-1, 1)])
        d /= max(np.linalg.norm(d), 1e-3)
        mb.add_segment(p, p + d * rng.uniform(0.25, 0.5), 0.025, rng.choice(["#f0d27a", "#d9b44a", "#c99a33"]))
    for i in range(24):
        a = i / 24 * math.tau
        p = np.array([math.cos(a) * 1.72, rng.uniform(0.1, 0.5), math.sin(a) * 1.72])
        d = np.array([math.cos(a), rng.uniform(-0.5, 0.2), math.sin(a)])
        mb.add_segment(p, p + d * rng.uniform(0.2, 0.4), 0.03, "#c99a33")
    # амбар
    bx, bz = 7.5, -25.0          # камера смотрит в −z: +x на экране слева
    mb.add("box", (bx, 3.0, bz), (9.0, 6.0, 8.0), color="#b91c1c")
    mb.add("wedge", (bx, 6.0, bz), (9.6, 3.4, 8.6), color="#57534e")
    mb.add("box", (bx, 6.05, bz + 4.05), (9.2, 0.25, 0.12), color="#f5f5f4")
    for sx in (-1, 1):
        mb.add("box", (bx + sx * 4.5, 3.0, bz + 4.02), (0.28, 6.0, 0.1), color="#f5f5f4")
    mb.add("box", (bx, 2.0, bz + 4.04), (3.6, 4.0, 0.08), color="#7f1d1d")
    for a_, b_ in (((bx - 1.8, 0.05), (bx + 1.8, 4.0)), ((bx - 1.8, 4.0), (bx + 1.8, 0.05))):
        mb.add_segment(np.array([a_[0], a_[1], bz + 4.1]), np.array([b_[0], b_[1], bz + 4.1]), 0.2, "#f5f5f4")
    for yy in (0.05, 2.0, 4.0):
        mb.add("box", (bx, yy, bz + 4.1), (3.8, 0.2, 0.06), color="#f5f5f4")
    mb.add("box", (bx, 7.2, bz + 4.05), (1.4, 1.2, 0.08), color="#1c1917")
    mb.add("box", (bx, 7.2, bz + 4.1), (1.6, 0.12, 0.06), color="#f5f5f4")
    # силос
    sx_, sz_ = 15.0, -27.0
    mb.add("cyl12", (sx_, 0, sz_), (3.6, 9.5, 3.6), color="#94a3b8")
    for k in range(5):
        mb.add("cyl12", (sx_, 1.6 + k * 1.8, sz_), (3.68, 0.14, 3.68), color="#64748b")
    mb.add("hemi", (sx_, 9.5, sz_), (3.6, 2.4, 3.6), color="#cbd5e1")
    # мельница (лопасти — отдельной сущностью)
    wx, wz = -8.0, -27.0
    mb.add("taper", (wx, 0, wz), (3.6, 9.0, 3.6), (0, 30, 0), color="#e7e5e4")
    mb.add("cone8", (wx, 9.0, wz), (3.0, 2.2, 3.0), color="#7c2d12")
    mb.add("box", (wx, 1.0, wz + 1.53), (1.0, 2.0, 0.1), color="#7c2d12")
    for yy, zz in ((4.0, 1.34), (6.5, 1.18)):
        mb.add("box", (wx, yy, wz + zz), (0.7, 0.7, 0.1), color="#1e3a5f")
    mb.add("cyl8", (wx, 8.6, wz + 0.9), (0.4, 1.2, 0.4), (90, 0, 0), color="#57534e")
    # заборы вокруг двора
    for pts in (((-12, 1), (-11, -11), (-19, -31)), ((12, 1), (11, -12), (20, -33)), ((-4, -32), (2, -32))):
        for a_, b_ in zip(pts, pts[1:]):
            M.deco_fence(mb, (a_[0], 0, a_[1]), (b_[0], 0, b_[1]), h=1.2, color="#8b5a2b")
    # тюки сена
    for (x, z, ry) in ((5.2, -8.5, 20), (4.0, -10.2, -10), (-5.0, -9.0, 70), (-6.2, -11.4, 30), (6.2, -10.0, 80)):
        mb.add("cyl12", (x, 0.75, z), (1.5, 1.4, 1.5), (0, ry, 90), color="#e2b84f")
        mb.add("disc", (x, 0.75, z), (1.2, 1, 1.2), (0, ry, 90), color="#c99a33")
    mb.add("box", (4.6, 1.7, -9.3), (1.6, 0.9, 1.0), (0, 15, 0), color="#e2b84f")
    # грядки и поле
    for i in range(9):
        z = -34 - i * 2.4
        mb.add("box", (-26 + rng.uniform(-1, 1), 0.15, z), (26, 0.3, 1.1), color="#6b4423")
        for j in range(14):
            mb.add("sphere", (-38 + j * 1.8 + rng.uniform(-0.3, 0.3), 0.45, z), (0.7, 0.6, 0.7),
                   color=rng.choice(["#4d7c0f", "#65a30d", "#3f6212"]))
    for i in range(8):
        z = -36 - i * 2.2
        mb.add("box", (26, 0.35, z), (24, 0.7, 1.4), color=rng.choice(["#eab308", "#facc15", "#ca8a04"]))
    # деревья и холмы
    for _ in range(26):
        a = rng.uniform(math.pi * 1.05, math.pi * 1.95)
        r = rng.uniform(32, 75)
        x, z = math.cos(a) * r, math.sin(a) * r
        M.deco_tree(mb, x, 0, z, rng.uniform(5, 9), color=rng.choice(["#4d7c0f", "#3f6212", "#65a30d"]), rng=rng)
    for (x, z) in ((-14, -6), (15, -5), (-19, -14), (21, -17), (-11, -20)):
        M.deco_tree(mb, x, 0, z, rng.uniform(5.5, 7.5), color="#4d7c0f", rng=rng)
    for _ in range(9):
        x = rng.uniform(-160, 160)
        mb.add("hemi", (x, -2, -150 - rng.uniform(0, 40)), (rng.uniform(60, 120), rng.uniform(18, 34), 60),
               color=rng.choice(["#5b8f3a", "#6e9f46", "#4f7f31"]))
    # кормушка и вода
    mb.add("box", (-2.7, 0.35, -3.6), (1.6, 0.3, 0.6), (0, -25, 0), color="#8b5a2b")
    mb.add("box", (-2.7, 0.52, -3.6), (1.4, 0.06, 0.42), (0, -25, 0), color="#fbbf24")
    mb.add("cyl12", (3.2, 0, -3.2), (1.0, 0.45, 1.0), color="#94a3b8")
    mb.add("disc", (3.2, 0.42, -3.2), (0.86, 1, 0.86), color="#60a5fa")
    static = M.E(mb.build(), parent=root)
    # облака (без тумана)
    cb = M.MeshBuilder()
    for _ in range(14):
        a = rng.uniform(math.pi * 1.0, math.pi * 2.0)
        r = rng.uniform(160, 260)
        cx, cz, cy = math.cos(a) * r, math.sin(a) * r, rng.uniform(55, 110)
        for k in range(rng.randint(3, 6)):
            s = rng.uniform(14, 26)
            cb.add("sphere", (cx + rng.uniform(-18, 18), cy + rng.uniform(-3, 4), cz + rng.uniform(-6, 6)),
                   (s * 1.6, s * 0.7, s), color="#ffffff")
    clouds = M.E(cb.build(), parent=root, emissive=0.85, fog=False)
    # лопасти мельницы
    blades_mb = M.MeshBuilder()
    for k in range(4):
        ang = k * 90
        blades_mb.add("box", (0, 0, 0), (0.18, 9.4, 0.12), (0, 0, ang), color="#57534e")
    for k in range(4):
        a = math.radians(k * 90)
        for j in range(4):
            r = 1.2 + j * 0.85
            cx, cy = -math.sin(a) * r, math.cos(a) * r
            blades_mb.add("box", (cx + math.cos(a) * 0.45, cy + math.sin(a) * 0.45, 0), (0.95, 0.06, 0.04),
                          (0, 0, k * 90), color="#e7e5e4")
        blades_mb.add("box", (-math.sin(a) * 2.7 + math.cos(a) * 0.45, math.cos(a) * 2.7 + math.sin(a) * 0.45, 0.03),
                      (0.85, 3.4, 0.02), (0, 0, k * 90), color="#f5f5f4")
    blades_mb.add("sphere", (0, 0, 0), (0.6, 0.6, 0.6), color="#44403c")
    blades = M.E(blades_mb.build(), parent=root, pos=(wx, 8.6, wz + 2.05))
    # курицы и корова
    chickens = [FarmAnimal(root, (rng.uniform(-3.5, 3.5), 0, rng.uniform(-6.0, -2.8)), rng, (-4.0, -6.5, 4.0, -2.4))
                for _ in range(6)]
    cb_, ch_, ct_ = _cow_parts()
    cow = M.E(cb_, parent=root, pos=(-3.6, 0, -11.5), rot=(0, 120, 0))
    cow_head = M.E(ch_, parent=cow, pos=(0, 1.5, 1.05))
    cow_tail = M.E(ct_, parent=cow, pos=(0, 1.6, -1.05))
    for e in (static, clouds, blades, cow):
        e.setTwoSided(True)
    root.sky = sky
    root.blades = blades
    root.chickens = chickens
    root.cow, root.cow_head, root.cow_tail = cow, cow_head, cow_tail
    root.cow_t = 0.0
    return root


def update_farm(farm, dt):
    farm.blades.rotation_z += 24 * dt
    for c in farm.chickens:
        c.update(dt)
    farm.cow_t += dt
    t = farm.cow_t
    # корова: щиплет траву, поднимает голову, машет хвостом
    graze = 0.5 + 0.5 * math.sin(t * 0.35)
    farm.cow_head.rotation_x = 10 + graze * 42 + math.sin(t * 5.0) * 3 * graze
    farm.cow_head.rotation_y = math.sin(t * 0.5) * 12 * (1 - graze)
    farm.cow_tail.rotation_z = math.sin(t * 2.6) * 22
    farm.cow_tail.rotation_x = 12 + math.sin(t * 1.3) * 6


# ═══════════════════════════════════════════════════════════════════════════
#  3D-СЦЕНА МЕНЮ / АНГАРА / МАГАЗИНА
# ═══════════════════════════════════════════════════════════════════════════

class Stage:
    def __init__(self, game):
        self.game = game
        self.root = Entity()
        self.sky = M.build_sky(self.root, top="#0c1630", bottom="#04060c", horizon="#101b36", radius=400)
        fb = M.MeshBuilder()
        fb.add("disc", (0, -0.75, 0), (160, 1, 160), color="#080d1a")
        self.floor = M.E(fb.build(), parent=self.root)
        rb = M.MeshBuilder()
        for r in (4.0, 7.0, 11.0, 16.0):
            rb.add("ring_thin", (0, -0.74, 0), (r, 1, r), color="#1e3a5f")
        self.rings = M.E(rb.build(), parent=self.root, emissive=1.0, alpha=0.55)
        self.podium = M.build_podium(self.root, 1.7)
        q = game.quality()
        self.fx = M.Effects(q["particles"], parent=self.root)
        self.bird_fx = q["bird_fx"]
        self.bird = None
        self.bird_key = None
        self.old = []
        self.appear_t = 1.0
        self.target_scale = 1.0
        self.yaw = 22.0
        self.pitch = 10.0
        self.zoom = 1.0
        self.dist = 6.0
        self.dist_t = 6.0
        self.cy = 1.0
        self.cy_t = 1.0
        self.spin = True
        self.drag = False
        self.orbit = False
        self.offset_x = 0.0
        self.offset_t = 0.0
        self.mote_t = 0.0
        self.idle_t = 0.0
        self.mode = "bird"          # bird / nest
        self.nest = None
        self.egg = None
        self.farm = None
        self.hatch_bird = None
        self.cam_pos = Vec3(0, 2, 8)

    def activate(self, orbit=False, offset=0.0):
        self.root.enabled = True
        self.orbit = orbit
        self.offset_t = offset
        camera.parent = scene
        camera.rotation_z = 0
        camera.fov = 60
        camera.clip_plane_far = 1500
        if self.mode == "nest":
            self._farm_light()
            return
        M.set_lighting(sun_dir=(0.45, -0.85, 0.55), sun_col="#fff4e6", amb_col="#5a6a90", fog_col="#070912",
                       fog_density=0.010, sun_power=1.0, amb_power=1.0)
        window.color = M.col("#070912")

    def _farm_light(self):
        M.set_lighting(sun_dir=(0.35, -0.8, -0.45), sun_col="#fff2d6", amb_col="#9fb6cf", fog_col="#d8eaf5",
                       fog_density=0.0045, sun_power=1.05, amb_power=0.95)
        window.color = M.col("#d8eaf5")

    def deactivate(self):
        self.root.enabled = False
        self._film(0.0)
        if self.bird is not None:
            self.bird.set_visible(False)

    def _film(self, ndc_x):
        try:
            lens = base.camLens
            fs = lens.getFilmSize()
            lens.setFilmOffset(-ndc_x * fs[0] * 0.5, 0)
        except Exception:
            pass

    # ── настройки / окно ─────────────────────────────────────────────────
    def apply_quality(self):
        q = self.game.quality()
        self.fx.quality = q["particles"]
        if q["bird_fx"] != self.bird_fx:
            self.bird_fx = q["bird_fx"]
            if self.bird is not None and self.bird_key is not None:
                key = self.bird_key
                self.bird_key = None
                destroy(self.bird)
                self.bird = None
                self.set_bird(*key, instant=True)

    def relayout(self):
        """Пропорции окна поменялись — пересчитать дистанцию камеры до птицы."""
        if self.bird is not None and self.mode == "bird":
            self._frame(self.bird, self.target_scale, instant=True)

    def _frame(self, b, scale, instant=False):
        h = b.height * scale
        r = b.radius * scale
        self.cy_t = h * 0.52
        hf = math.radians(camera.fov)
        vf = 2 * math.atan(math.tan(hf / 2) / max(ar(), 0.1))
        extent = max(h * 0.62, r * 1.05, 0.7)
        self.dist_t = extent / math.tan(vf / 2) * 1.45
        if instant:
            self.cy, self.dist = self.cy_t, self.dist_t

    # ── птица ────────────────────────────────────────────────────────────
    def set_bird(self, bird_id, skin=0, evolved=False, instant=False, statue=False):
        key = (bird_id, skin, evolved)
        if key == self.bird_key and self.bird is not None:
            self.bird.set_visible(True)
            return
        if self.bird is not None:
            self.old.append([self.bird, 0.0])
        self.bird_key = key
        b = M.BirdModel(bird_id, skin, evolved, parent=self.root, particles=self.bird_fx)
        b.fx_sink = self.fx
        b.scale = 1.15 * D.get_bird(bird_id).get("size", 1.0)
        self.target_scale = b.scale_x
        b.rotation_y = 0
        self.bird = b
        self.appear_t = 1.0 if instant else 0.0
        if not instant:
            b.scale = 0.001
            self.fx.burst(Vec3(0, 0.6, 0), UI["cyan"], 14, 4, 0.6, 0.12, gravity=1)
        self._frame(b, self.target_scale, instant)

    def clear_bird(self):
        if self.bird is not None:
            self.old.append([self.bird, 0.0])
        self.bird = None
        self.bird_key = None

    # ── гнездо на ферме для магазина ─────────────────────────────────────
    def show_nest(self, on=True):
        if on:
            self.mode = "nest"
            if self.nest is None:
                self.nest = Entity(parent=self.root)
                M.build_nest(self.nest)
                self.egg = M.EggModel(parent=self.nest, y=0.25)
                self.egg.scale = 1.0
            if self.farm is None:
                self.farm = build_farm(self.root)
            self.farm.enabled = True
            self.farm.sky.enabled = True
            self.sky.enabled = self.floor.enabled = self.rings.enabled = False
            self.nest.enabled = True
            self.nest.position = (0, 0, 0)
            self.podium.enabled = False
            self.clear_bird()
            self.cy_t = 1.0
            self.dist_t = 5.6
            self.yaw, self.pitch = 0.0, 11.0
            self._farm_light()
        else:
            self.mode = "bird"
            if self.nest is not None:
                self.nest.enabled = False
            if self.farm is not None:
                self.farm.enabled = False
                self.farm.sky.enabled = False
            self.sky.enabled = self.floor.enabled = self.rings.enabled = True
            self.podium.enabled = True
            self.yaw, self.pitch = 22.0, 10.0

    def update(self, dt):
        if not self.root.enabled:
            return
        # исчезновение старых моделей
        alive = []
        for item in self.old:
            m, t = item
            t += dt
            item[1] = t
            if t >= 0.25:
                destroy(m)
            else:
                m.scale = max(0.001, m.scale_x * (1 - t / 0.25))
                alive.append(item)
        self.old = alive
        if self.bird is not None:
            if self.appear_t < 1.0:
                self.appear_t = min(1.0, self.appear_t + dt / 0.45)
                self.bird.scale = max(0.001, self.target_scale * ease_out_back(self.appear_t))
            self.bird.animate(dt, "static", 0, 0, 0, False)
        if self.hatch_bird is not None:
            self.hatch_bird.animate(dt, "static", 0, 0, 0, False)
        # орбита: перетаскивание мышью
        if self.orbit:
            if mouse.left and self.drag:
                v = mouse.velocity
                self.yaw += v[0] * 300
                self.pitch = D.clamp(self.pitch - v[1] * 200, -15, 55)
                self.idle_t = 0.0
            self.idle_t += dt
        if self.spin and not (self.orbit and mouse.left and self.drag):
            spd = 14.0 if self.idle_t > 2.0 or not self.orbit else 0.0
            if self.bird is not None:
                self.bird.rotation_y += spd * dt
            elif self.mode == "nest" and self.nest is not None:
                self.nest.rotation_y += 6 * dt
        k = min(1.0, dt * 5)
        self.dist += (self.dist_t * self.zoom - self.dist) * k
        self.cy += (self.cy_t - self.cy) * k
        self.offset_x += (self.offset_t - self.offset_x) * k
        self._film(self.offset_x)
        d = Vec3(math.sin(math.radians(self.yaw)) * math.cos(math.radians(self.pitch)),
                 math.sin(math.radians(self.pitch)),
                 math.cos(math.radians(self.yaw)) * math.cos(math.radians(self.pitch)))
        target = Vec3(0, self.cy, 0)
        camera.position = target + d * self.dist
        camera.lookAt(target, Vec3(0, 1, 0))
        t = time.time()
        if self.mode == "nest" and self.farm is not None:
            update_farm(self.farm, dt)
            # пыльца и пух над двором
            self.mote_t += dt * 3 * max(0.2, self.fx.q)
            while self.mote_t >= 1:
                self.mote_t -= 1
                self.fx.mote(Vec3(random.uniform(-6, 6), random.uniform(0.0, 2.5), random.uniform(-7, 2)),
                             random.choice(["#fff7c2", "#fde68a", "#ffffff"]), 0.035, 6.0,
                             (random.uniform(-0.15, 0.15), random.uniform(0.05, 0.2), 0), 0.7)
        else:
            if self.podium.enabled:
                self.podium.rim.set_shader_input("emissive", 0.7 + 0.3 * math.sin(t * 2.0))
            self.mote_t += dt * 6 * max(0.2, self.fx.q)
            while self.mote_t >= 1:
                self.mote_t -= 1
                a = random.uniform(0, math.tau)
                rr = random.uniform(1.5, 7)
                self.fx.mote(Vec3(math.cos(a) * rr, random.uniform(-0.5, 0.5), math.sin(a) * rr),
                             random.choice([UI["cyan"], "#3b82f6", "#a78bfa"]), 0.05, 5.0,
                             (0, random.uniform(0.15, 0.4), 0), 0.8)
        self.fx.step(dt)

    def input(self, key):
        if not self.root.enabled:
            return
        if key == "left mouse down":
            self.drag = self.orbit and mouse.hovered_entity is None
        elif key == "left mouse up":
            self.drag = False
        elif self.orbit and mouse.hovered_entity is None:
            if key == "scroll up":
                self.zoom = max(0.55, self.zoom - 0.08)
            elif key == "scroll down":
                self.zoom = min(1.7, self.zoom + 0.08)


# ═══════════════════════════════════════════════════════════════════════════
#  ОБЩИЕ ВИДЖЕТЫ
# ═══════════════════════════════════════════════════════════════════════════

class TopBar:
    def __init__(self, game, parent, title, back=None):
        self.game = game
        a = ar()
        self.root = Entity(parent=parent)
        M.ui_rect(self.root, (0, 0.465), (a * 1.02, 0.075), UI["bg"], 0.82, z=0.01)
        M.ui_rect(self.root, (0, 0.4275), (a * 1.02, 0.0025), UI["border"], 0.9)
        x = -a / 2 + 0.025
        if back:
            M.Btn("‹ НАЗАД", self.root, (x + 0.07, 0.465), (0.14, 0.046), on_click=back, text_scale=0.85)
            x += 0.165
        M.label(title, self.root, (x, 0.465), 1.25, UI["text"], origin=(-0.5, 0), bold=True)
        self.chips = []
        self.refresh()

    def refresh(self):
        for c in self.chips:
            destroy(c)
        s = self.game.save
        x = ar() / 2 - 0.02
        vals = [("МУТАГЕН", str(s.mutagens), UI["green"]), ("SP", D.fmt_int(s.sp), UI["violet"]),
                ("ПЕРЬЯ", D.fmt_int(s.feathers), UI["amber"])]
        self.chips = []
        for name, v, c in vals:
            ch = M.Chip(f"{name}  {v}", self.root, (x, 0.465), c, "#0b1222", h=0.036, scale=0.78, origin="right")
            self.chips.append(ch)
            x -= ch.w + 0.01


class Toast(Entity):
    def __init__(self, parent, text, color, y):
        super().__init__(parent=parent, position=(-ar() / 2 + 0.02, y, -0.8))
        self.lbl = M.label(text, self, (0.02, 0), 0.85, UI["text"], origin=(-0.5, 0), z=-0.01)
        w = M.text_width(self.lbl) + 0.04
        self.bg = M.ui_rect(self, (w / 2, 0), (w, 0.048), UI["bg2"], 0.94, 0.01)
        self.bar = M.ui_rect(self, (0.004, 0), (0.006, 0.048), color, 1.0, 0.003, z=-0.005)
        self.t = 3.2
        self.x0 = self.x
        self.x = self.x0 - 0.3

    def tick(self, dt):
        self.t -= dt
        self.x += (self.x0 - self.x) * min(1.0, dt * 10)
        if self.t < 0.4:
            a = max(0.0, self.t / 0.4)
            self.bg.color = M.col(UI["bg2"], 0.94 * a)
            self.lbl.color = M.col(UI["text"], a)
            self.bar.color = Color(self.bar.color[0], self.bar.color[1], self.bar.color[2], a)
        return self.t > 0


class Modal:
    def __init__(self, game, title, text, on_yes=None, on_no=None, yes="ДА", no="ОТМЕНА", danger=False):
        self.game = game
        self.root = Entity(parent=camera.ui, z=-0.9)
        self.on_yes, self.on_no = on_yes, on_no
        fullscreen_rect(self.root, "#000000", 0.6, z=0.02, collider=True)
        p = M.Panel(self.root, (0, 0), (0.62, 0.3), alpha=0.97, border=UI["red"] if danger else UI["border_hi"])
        M.label(title, p, (0, 0.105), 1.35, UI["text"], origin=(0, 0.5), bold=True)
        M.label(wrap(text, 52), p, (0, 0.045), 0.85, UI["text_dim"], origin=(0, 0.5))
        if no:
            M.Btn(no, p, (-0.14, -0.1), (0.24, 0.06), on_click=self._no)
            M.Btn(yes, p, (0.14, -0.1), (0.24, 0.06), on_click=self._yes, bold=True,
                  accent=UI["red"] if danger else UI["cyan"], color="#2a0f1a" if danger else UI["panel_hi"])
        else:
            M.Btn(yes, p, (0, -0.1), (0.26, 0.06), on_click=self._yes, bold=True, accent=UI["cyan"])

    def _yes(self):
        self.game.close_modal(self)
        if self.on_yes:
            self.on_yes()

    def _no(self):
        self.game.close_modal(self)
        if self.on_no:
            self.on_no()

    def destroy(self):
        destroy(self.root)


class PasswordModal(Entity):
    """Окно пароля для служебного доступа. Ввод маскируется, после 3 ошибок — пауза."""

    def __init__(self, game, on_ok):
        super().__init__(parent=camera.ui, z=-0.9)
        self.game, self.on_ok = game, on_ok
        fullscreen_rect(self, "#000000", 0.65, z=0.02, collider=True)
        p = M.Panel(self, (0, 0), (0.6, 0.33), alpha=0.97, border=UI["magenta"])
        self.p = p
        M.label("СЛУЖЕБНЫЙ ДОСТУП", p, (0, 0.13), 1.3, UI["magenta"], origin=(0, 0.5), bold=True)
        M.label("Введите пароль администратора", p, (0, 0.075), 0.8, UI["text_dim"], origin=(0, 0.5))
        self.field = M.Btn("", p, (0, 0.01), (0.46, 0.058), color="#0b1222", border=UI["magenta"], sound=None)
        self.lbl = M.label("", p, (-0.215, 0.01), 1.0, UI["text"], origin=(-0.5, 0), z=-0.05)
        self.err = M.label("", p, (0, -0.04), 0.72, UI["red"], origin=(0, 0))
        M.Btn("ОТМЕНА", p, (-0.12, -0.115), (0.2, 0.055), on_click=self._no)
        M.Btn("ВОЙТИ", p, (0.12, -0.115), (0.2, 0.055), on_click=self._yes, bold=True, accent=UI["magenta"])
        self.value = ""
        self.cursor_t = 0.0
        self.shake = 0.0
        self._render()

    def _locked_left(self):
        return max(0.0, self.game.admin_lock_until - time.time())

    def _render(self):
        cur = "|" if int(self.cursor_t * 2) % 2 == 0 else " "
        M.set_text(self.lbl, "•" * len(self.value) + cur)
        left = self._locked_left()
        if left > 0:
            M.set_text(self.err, f"Слишком много попыток. Подождите {int(left) + 1} с")

    def update(self):
        from ursina import time as utime
        dt = utime.dt
        self.cursor_t += dt
        if self.shake > 0:
            self.shake = max(0.0, self.shake - dt)
            self.p.x = math.sin(self.shake * 70) * 0.012 * (self.shake / 0.35)
        elif self.p.x != 0:
            self.p.x = 0
        self._render()

    def text_input(self, key):
        if self._locked_left() > 0 or len(self.value) >= 32 or not key or not key.isprintable():
            return
        self.value += key

    def input(self, key):
        if key in ("backspace", "backspace hold"):
            self.value = self.value[:-1]

    def _yes(self):
        g = self.game
        if self._locked_left() > 0:
            self.shake = 0.35
            return
        if D.check_admin_password(self.value):
            g.close_modal(self)
            self.on_ok()
            return
        g.admin_tries += 1
        self.value = ""
        self.shake = 0.35
        g.audio.play("error", 0.7)
        if g.admin_tries >= D.ADMIN_MAX_TRIES:
            g.admin_tries = 0
            g.admin_lock_until = time.time() + D.ADMIN_LOCKOUT
        else:
            M.set_text(self.err, f"Неверный пароль · осталось попыток: {D.ADMIN_MAX_TRIES - g.admin_tries}")

    def _no(self):
        self.game.close_modal(self)

    def destroy(self):
        destroy(self)


class SearchBox(Entity):
    def __init__(self, parent, pos, size, on_change, placeholder="Поиск…"):
        super().__init__(parent=parent, position=(pos[0], pos[1], -0.02))
        w, h = size
        self.w = w
        self.box = M.Btn("", self, (0, 0), size, color="#0b1222", radius=0.01, sound=None, on_click=self._focus)
        self.lbl = M.label(placeholder, self, (-w / 2 + 0.012, 0), 0.8, UI["text_mute"], origin=(-0.5, 0), z=-0.05)
        self.placeholder = placeholder
        self.value = ""
        self.focused = False
        self.on_change = on_change
        self.cursor_t = 0.0

    def _focus(self):
        self.focused = True
        self.box.set_border(UI["cyan"])

    def _render(self):
        if self.value or self.focused:
            cur = "|" if (self.focused and int(self.cursor_t * 2) % 2 == 0) else ""
            M.set_text(self.lbl, self.value + cur)
            self.lbl.color = M.col(UI["text"])
        else:
            M.set_text(self.lbl, self.placeholder)
            self.lbl.color = M.col(UI["text_mute"])

    def update(self):
        from ursina import time as utime
        self.cursor_t += utime.dt
        self._render()

    def input(self, key):
        if key == "left mouse down" and not self.box.hovered:
            if self.focused:
                self.focused = False
                self.box.set_border(UI["border"], 0.9)
        if not self.focused:
            return
        if key in ("backspace", "backspace hold"):
            self.value = self.value[:-1]
            self.on_change(self.value)
        elif key in ("escape", "enter"):
            self.focused = False
            self.box.set_border(UI["border"], 0.9)

    def text_input(self, key):
        if not self.focused or len(self.value) >= 16:
            return
        self.value += key
        self.on_change(self.value)


class Logo(Entity):
    """Логотип: собственный рубленый шрифт (PIL) + бегущий блик в шейдере."""

    def __init__(self, parent, pos, scale=1.0, height=0.135, center=False):
        super().__init__(parent=parent, position=(pos[0], pos[1], -0.02), scale=scale)
        tex, aspect, cap = M.title_logo_texture()
        h = height
        w = h * aspect
        x0 = -w / 2 if center else -0.26
        self.w, self.aspect = w, aspect
        self.img = Entity(parent=self, model="quad", texture=tex, scale=(w, h), x=x0 + w / 2, y=0.012, z=-0.001)
        self.shader_ok = False
        sh = M.logo_shader()
        if sh is not None:
            try:
                self.img.setShader(sh)
                self.img.setShaderInput("shine", -3.0)
                self.img.setShaderInput("aspect", float(aspect))
                self.shader_ok = True
            except Exception:
                self.shader_ok = False
        sub_y = 0.012 - h * 0.5 - 0.006
        org = (0, 0) if center else (-0.5, 0)
        self.sub = M.label("ПЕРНАТЫЕ ВОЙНЫ МАГИСТРАЛЬСКА", self, ((0.0 if center else x0 + 0.012), sub_y),
                           0.82, UI["text_dim"], origin=org)
        bx = x0 + w - 0.055 if not center else w / 2 - 0.05
        self.badge = M.Chip(D.VERSION_FULL, self, (bx, sub_y if not center else sub_y - 0.035), UI["magenta"],
                            "#ffffff", h=0.028, scale=0.72)
        self.t0 = time.time() - 1.2
        self._shine = None

    def update(self):
        if not self.shader_ok:
            return
        t = (time.time() - self.t0) % 4.8
        run = 1.5
        pos = -1.6 + (t / run) * (self.aspect + 3.2) if t < run else -9.0
        if pos != self._shine:
            self._shine = pos
            self.img.setShaderInput("shine", pos)


def preview_tex(game, bird_id, evolved=False):
    return game.preview(bird_id, evolved)


class BirdCard(Entity):
    W, H = 0.128, 0.178

    def __init__(self, parent, game, bird_id, pos, on_click, selected=False):
        super().__init__(parent=parent, position=(pos[0], pos[1], -0.02))
        self.game = game
        self.bird_id = bird_id
        b = D.get_bird(bird_id)
        st = game.save.bird(bird_id)
        owned = st is not None
        evolved = bool(st and st["evolved"])
        W, H = self.W, self.H
        rc = D.RARITIES[b["wG"]]["color"]
        self.btn = M.Btn("", self, (0, 0), (W, H), color="#0d1529", radius=0.012,
                         border=UI["cyan"] if selected else (rc if owned else "#26324a"), on_click=on_click,
                         sound="click", z=0.0)
        glow = Entity(parent=self, model=M.gradient_mesh(W - 0.008, 0.1, "#0d1529", rc, horizontal=False),
                      y=0.025, z=-0.008)
        glow.color = Color(1, 1, 1, 0.22 if owned else 0.08)
        M.make_transparent(glow)
        tex = preview_tex(game, bird_id, evolved)
        img = Entity(parent=self, model="quad", texture=tex, scale=(0.112, 0.112), y=0.028, z=-0.012)
        if not owned:
            img.color = M.col("#0a0f1c", 1.0)
            M.label("?", self, (0, 0.03), 2.0, "#334155", origin=(0, 0), z=-0.02, bold=True)
        name = D.bird_display_name(bird_id, evolved)
        nm = M.label(name, self, (0, -0.045), 0.66, UI["text"] if owned else UI["text_mute"], origin=(0, 0),
                     z=-0.02, bold=True)
        if M.text_width(nm) > W - 0.01:
            nm.scale = 0.66 * (W - 0.01) / M.text_width(nm)
        cls = D.CLASSES[b["cls"]]
        M.label(cls["abbr"], self, (-W / 2 + 0.008, H / 2 - 0.006), 0.55, cls["color"], z=-0.02, bold=True)
        stars = st["stars"] if owned else D.start_stars(bird_id)
        M.StarRow(self, (0, -0.066), stars if owned else 0, 6, 0.013, 0.002, origin="center",
                  color_on=D.STARS[max(1, stars)]["color"])
        txt = f"Ур. {st['level']}" if owned else D.RARITIES[b["wG"]]["name"]
        M.label(txt, self, (0, -0.079), 0.55, UI["text_dim"] if owned else rc, origin=(0, 0.5), z=-0.02)
        if evolved:
            M.Chip(D.EVO_TAG, self, (W / 2 - 0.006, H / 2 - 0.016), UI["evo_tag"], "#0b1222", h=0.02, scale=0.5,
                   origin="right")
        if bird_id == "phoenix":
            gt = M.GradientTag(D.UNIQUE_TAG, self, (0, H / 2 - 0.016), h=0.018, scale=0.42, z=-0.03)
            gt.x = W / 2 - 0.006 - gt.w - (0.04 if evolved else 0.0)
        if owned and game.save.upgrade_ready(bird_id):
            M.Chip("!", self, (W / 2 - 0.006, -H / 2 + 0.016), UI["amber"], "#0b1222", h=0.02, scale=0.6,
                   origin="right")


# ═══════════════════════════════════════════════════════════════════════════
#  ЭКРАН ЗАГРУЗКИ
# ═══════════════════════════════════════════════════════════════════════════

class LoadingScreen:
    def __init__(self, title="ЗАГРУЗКА", tip=None, subtitle=""):
        self.title, self.subtitle = title, subtitle
        self.tip = tip or random.choice(D.LOADING_TIPS)
        self.value = 0.0
        self.text = ""
        self.root = None
        self._build()

    def _build(self):
        if self.root is not None:
            destroy(self.root)
        self.root = Entity(parent=camera.ui, z=-0.95)
        fullscreen_rect(self.root, UI["bg"], 1.0, z=0.05, collider=True)
        a = ar()
        rng = random.Random(7)
        for i in range(14):
            M.ui_rect(self.root, (rng.uniform(-a / 2, a / 2), rng.uniform(-0.5, 0.5)),
                      (rng.uniform(0.002, 0.004), rng.uniform(0.002, 0.004)), UI["cyan"], 0.4, z=0.04)
        Logo(self.root, (0.0, 0.14), 1.0, center=True)
        M.label(self.title, self.root, (0, -0.06), 1.1, UI["cyan"], origin=(0, 0.5), bold=True)
        self.bar = M.Bar(self.root, (0, -0.12), (0.6, 0.016), UI["cyan"], radius=0.008, border=UI["border"],
                         value=self.value)
        self.step = M.label("", self.root, (0, -0.15), 0.8, UI["text_dim"], origin=(0, 0.5))
        M.label("Совет: " + self.tip, self.root, (0, -0.33), 0.85, UI["text_mute"], origin=(0, 0.5))
        if self.subtitle:
            M.label(self.subtitle, self.root, (0, -0.21), 0.85, UI["text"], origin=(0, 0.5))
        if self.text:
            M.set_text(self.step, f"{self.text} · {int(self.value * 100)}%")

    def relayout(self):
        self._build()

    def set(self, frac, text=""):
        self.value = max(self.value, D.clamp(frac, 0, 1))
        self.bar.set(self.value)
        if text:
            self.text = text
            M.set_text(self.step, f"{text} · {int(self.value * 100)}%")

    def destroy(self):
        destroy(self.root)


# ═══════════════════════════════════════════════════════════════════════════
#  ГЛАВНОЕ МЕНЮ
# ═══════════════════════════════════════════════════════════════════════════

class MenuScreen:
    def __init__(self, game):
        self.game = game
        s = game.save
        self.root = Entity(parent=camera.ui)
        a = ar()
        game.stage.activate(orbit=False, offset=0.28)
        st = s.bird(s.selected)
        game.stage.set_bird(s.selected, st["skin"], st["evolved"])
        game.audio.play_music("menu")
        # затемнение слева
        Entity(parent=self.root, model=M.gradient_mesh(a * 0.62, 1.0, (0.027, 0.035, 0.07, 0.92), (0.027, 0.035, 0.07, 0.0)),
               x=-a / 2 + a * 0.31, z=0.05)
        lx = -a / 2 + 0.33
        self.logo = Logo(self.root, (lx - 0.04, 0.34), 1.0)
        M.Btn("ИГРАТЬ", self.root, (lx, 0.16), (0.5, 0.095), color="#0b3b4a", accent=UI["cyan"], bold=True,
              text_scale=1.7, on_click=lambda: game.goto("play"))
        ready = s.upgrade_ready(s.selected)
        M.Btn("АНГАР" + ("  (!)" if ready else ""), self.root, (lx, 0.055), (0.5, 0.065), on_click=lambda: game.goto("hangar"),
              text_scale=1.05)
        M.Btn("МАГАЗИН", self.root, (lx, -0.02), (0.5, 0.065), on_click=lambda: game.goto("shop"), text_scale=1.05,
              accent=UI["amber"])
        M.Btn("НАСТРОЙКИ", self.root, (lx, -0.095), (0.5, 0.065), on_click=lambda: game.goto("settings"),
              text_scale=1.05)
        M.Btn("ВЫХОД", self.root, (lx, -0.17), (0.5, 0.055), on_click=game.ask_quit, color="#1a0f18",
              accent=UI["red"], text_scale=0.95)
        # новости (раскрывающаяся панель)
        self.news = NewsPanel(game, self.root, (lx, -0.345))
        # статистика
        stt = s.stats
        sp = M.Panel(self.root, (a / 2 - 0.3, 0.37), (0.54, 0.13), alpha=0.82)
        M.label("СТАТИСТИКА", sp, (-0.255, 0.05), 0.75, UI["cyan"], bold=True)
        vals = [("Победы", stt["wins"], UI["green"]), ("Бои", stt["battles"], UI["text"]),
                ("Сбито", stt["kills"], UI["red"]), ("Мутагены", stt["mutagens"], UI["violet"])]
        for i, (n, v, c) in enumerate(vals):
            x = -0.2 + i * 0.135
            M.label(D.fmt_int(v), sp, (x, 0.005), 1.5, c, origin=(0, 0), bold=True)
            M.label(n, sp, (x, -0.04), 0.7, UI["text_dim"], origin=(0, 0))
        # чип выбранной птицы
        bid = s.selected
        b = D.get_bird(bid)
        chip = M.Panel(self.root, (a / 2 - 0.3, -0.36), (0.54, 0.13), alpha=0.85, border=UI["cyan"])
        Entity(parent=chip, model="quad", texture=game.preview(bid, st["evolved"]), scale=0.11, x=-0.2, z=-0.01)
        M.label(D.bird_display_name(bid, st["evolved"]), chip, (-0.135, 0.04), 1.15, UI["text"], bold=True)
        cls = D.CLASSES[b["cls"]]
        M.label(f"{cls['name']} · {D.RARITIES[b['wG']]['name']}", chip, (-0.135, 0.0), 0.75, cls["color"])
        M.StarRow(chip, (-0.135, -0.035), st["stars"], 6, 0.018, 0.003, color_on=D.STARS[st["stars"]]["color"])
        M.label(f"Ур. {st['level']} / {D.level_cap(st['stars'])}", chip, (0.0, -0.035), 0.75, UI["text_dim"],
                origin=(-0.5, 0))
        M.Btn("СМЕНИТЬ", chip, (0.19, -0.035), (0.12, 0.04), on_click=lambda: game.goto("hangar"), text_scale=0.7)
        # подвал
        M.label(f"{D.GAME_TITLE} {D.VERSION_FULL} · процедурные модели, текстуры и звук · прогресс: save.json · "
                f"P/ESC — пауза в бою", self.root, (0, -0.48), 0.62, UI["text_mute"], origin=(0, 0))
        # статус Hyper Bird и звание
        hp = M.Panel(self.root, (a / 2 - 0.3, 0.215), (0.54, 0.12), alpha=0.82,
                     border=D.HYPER["color"] if s.hyper_active() else None)
        M.label(D.HYPER["name"].upper(), hp, (-0.255, 0.045), 0.75, D.HYPER["color"], bold=True)
        self.hyper_lbl = M.label("", hp, (-0.255, 0.008), 0.72, UI["text"])
        pr = s.rank_state("premier")
        name, c, _ = D.elo_info(pr)
        M.label("ПРЕМЬЕР", hp, (0.06, 0.045), 0.62, UI["text_dim"], bold=True)
        M.label(name, hp, (0.06, 0.012), 1.05, c, bold=True)
        cr = s.rank_state("comp")
        rn, rc, _ = D.rank_info(cr)
        M.label("ЗВАНИЕ", hp, (-0.255, -0.03), 0.62, UI["text_dim"], bold=True)
        M.label(rn, hp, (-0.16, -0.03), 0.7, rc, bold=True)
        self._hyper_t = 0.0
        self._tick_hyper()
        self.top = None

    def _tick_hyper(self):
        s = self.game.save
        if s.hyper_active():
            M.set_text(self.hyper_lbl, f"Активен · осталось {D.fmt_hms(s.hyper_left())}")
            self.hyper_lbl.color = M.col(UI["green"])
        else:
            M.set_text(self.hyper_lbl, f"Не активен · {D.fmt_int(D.HYPER['price'])} перьев / час")
            self.hyper_lbl.color = M.col(UI["text_dim"])

    def update(self, dt):
        self._hyper_t += dt
        if self._hyper_t >= 1.0:
            self._hyper_t = 0.0
            self._tick_hyper()

    def input(self, key):
        if key == "escape" and self.news.expanded:
            self.news.collapse()

    def destroy(self):
        destroy(self.root)


class NewsPanel(Entity):
    """Новости: свёрнуто — 3 свежих пункта; развёрнуто — весь список изменений по версиям."""
    W, H = 0.5, 0.2

    def __init__(self, game, parent, pos):
        super().__init__(parent=parent, position=(pos[0], pos[1], -0.02))
        self.game = game
        self.expanded = False
        self.ver_i = 0
        self.scroll = 0.0
        self.max_scroll = 0.0
        self.anim = 1.0
        self.big = None
        self.small = Entity(parent=self)
        P = M.Panel(self.small, (0, 0), (self.W, self.H), alpha=0.82)
        M.label("НОВОСТИ", P, (-0.235, 0.085), 0.8, UI["cyan"], bold=True)
        M.Btn("Все обновления  >", P, (0.145, 0.078), (0.19, 0.03), text_scale=0.58, color=UI["panel_hi"],
              accent=UI["cyan"], on_click=self.expand)
        latest = D.CHANGELOG[0]
        for i, txt in enumerate(latest["items"][:3]):
            y = 0.048 - i * 0.05
            M.Chip(latest["ver"], P, (-0.235, y - 0.008), UI["violet"], "#0b1222", h=0.022, scale=0.55)
            lines = wrap(txt, 46).split("\n")
            if len(lines) > 2:
                lines = [lines[0], lines[1].rstrip(".,;:") + "…"]
            M.label("\n".join(lines), P, (-0.18, y), 0.58, UI["text_dim"])

    # ── развёрнутая панель ───────────────────────────────────────────────
    def expand(self):
        if self.expanded:
            return
        self.expanded = True
        self.game.audio.play("whoosh", 0.4)
        self._build_big()
        self.anim = 0.0

    def collapse(self):
        if not self.expanded:
            return
        self.expanded = False
        if self.big is not None:
            destroy(self.big)
            self.big = None

    def _set_ver(self, i):
        self.ver_i = i
        self.scroll = 0.0
        self._build_big()

    def _build_big(self):
        if self.big is not None:
            destroy(self.big)
        a = ar()
        self.big = Entity(parent=camera.ui, z=-0.5)
        dim = fullscreen_rect(self.big, "#000000", 0.55, z=0.03, collider=True)
        dim.on_click = self.collapse
        bw, bh = min(a - 0.1, 1.15), 0.8
        self.big_w, self.big_h = bw, bh
        self.frame = Entity(parent=self.big, z=0.0)
        P = M.Panel(self.frame, (0, 0), (bw, bh), alpha=0.97, border=UI["cyan"])
        P.bg.collider = "box"
        M.label("НОВОСТИ И ОБНОВЛЕНИЯ", P, (-bw / 2 + 0.03, bh / 2 - 0.04), 1.2, UI["cyan"], bold=True)
        M.Btn("Свернуть  ˅" if M._supported("˅") else "Свернуть", P, (bw / 2 - 0.1, bh / 2 - 0.04), (0.16, 0.04),
              text_scale=0.7, on_click=self.collapse)
        # версии слева
        vx = -bw / 2 + 0.03
        for i, ch in enumerate(D.CHANGELOG):
            y = bh / 2 - 0.11 - i * 0.075
            sel = i == self.ver_i
            M.Btn("", P, (vx + 0.1, y), (0.2, 0.065), color="#0b2a3a" if sel else UI["panel_hi"],
                  border=UI["cyan"] if sel else UI["border"], on_click=lambda i=i: self._set_ver(i))
            M.label(ch["ver"], P, (vx + 0.015, y + 0.012), 0.95, UI["text"] if sel else UI["text_dim"],
                    origin=(-0.5, 0), bold=True, z=-0.06)
            M.label(f"изменений: {len(ch['items'])}", P, (vx + 0.015, y - 0.016), 0.52, UI["text_mute"],
                    origin=(-0.5, 0), z=-0.06)
            if i == 0:
                M.Chip("НОВОЕ", P, (vx + 0.145, y + 0.012), UI["green"], "#0b1222", h=0.02, scale=0.5)
        # список изменений справа, с прокруткой колесом
        ch = D.CHANGELOG[self.ver_i]
        cx0 = vx + 0.23
        cw = bw / 2 - 0.03 - cx0
        M.label(f"{ch['ver']} · {ch['title']}", P, (cx0, bh / 2 - 0.095), 0.9, UI["text"], bold=True)
        self.view_top = bh / 2 - 0.135
        self.view_bot = -bh / 2 + 0.03
        self.list = Entity(parent=P, z=-0.02)
        chars = max(30, int(cw / 0.0108))
        y = 0.0
        self.rows = []
        for txt in ch["items"]:
            lines = wrap(txt, chars)
            n = lines.count("\n") + 1
            dot = M.ui_rect(self.list, (cx0 + 0.006, -y - 0.012), (0.008, 0.008), UI["cyan"], 1.0, 0.002)
            lb = M.label(lines, self.list, (cx0 + 0.022, -y), 0.68, UI["text_dim"])
            h = n * 0.0178 + 0.02
            self.rows.append((dot, lb, y, h))
            y += h
        self.content_h = y
        self.max_scroll = max(0.0, y - (self.view_top - self.view_bot))
        self.scroll = D.clamp(self.scroll, 0.0, self.max_scroll)
        if self.max_scroll > 0:
            M.label("колесо мыши — прокрутка", P, (bw / 2 - 0.03, -bh / 2 + 0.018), 0.5, UI["text_mute"],
                    origin=(0.5, 0))
        self._apply_scroll()

    def _apply_scroll(self):
        self.list.y = self.view_top + self.scroll
        for dot, lb, y, h in self.rows:
            top = self.view_top - y + self.scroll
            vis = top <= self.view_top + 0.001 and top - h >= self.view_bot - 0.001
            if dot.enabled != vis:
                dot.enabled = vis
                lb.enabled = vis

    def input(self, key):
        if not self.expanded:
            return
        if key in ("scroll down", "scroll up") and self.max_scroll > 0:
            self.scroll = D.clamp(self.scroll + (0.06 if key == "scroll down" else -0.06), 0.0, self.max_scroll)
            self._apply_scroll()

    def update(self):
        if self.big is not None and self.anim < 1.0:
            from ursina import time as utime
            self.anim = min(1.0, self.anim + utime.dt / 0.18)
            k = ease_out_back(self.anim)
            self.frame.scale = (0.6 + 0.4 * k, 0.3 + 0.7 * k, 1)

    def on_destroy(self):
        if self.big is not None:
            destroy(self.big)
            self.big = None


# ═══════════════════════════════════════════════════════════════════════════
#  АНГАР
# ═══════════════════════════════════════════════════════════════════════════

class HangarScreen:
    PER_PAGE = 12

    def __init__(self, game, bird_id=None, open_upgrade=False):
        self.game = game
        s = game.save
        self.root = Entity(parent=camera.ui)
        self.cur = bird_id or s.selected
        self.filter = "all"
        self.only_mine = False
        self.sort_i = 0
        self.query = ""
        self.page = 0
        self.tab = None
        self.tab_panel = None
        self.expanded = None
        self.upgrade = None
        game.stage.activate(orbit=True, offset=-0.075)
        game.audio.play_music("menu")
        self.top = TopBar(game, self.root, "АНГАР", back=lambda: game.goto("menu"))
        a = ar()
        # левая панель
        self.left = Entity(parent=self.root)
        # правая панель
        self.grid_root = Entity(parent=self.root)
        gx = a / 2 - 0.3
        self.gx = gx
        self.grid_panel = M.Panel(self.grid_root, (gx, -0.035), (0.565, 0.85), alpha=0.82, z=0.02)
        self.grid_panel.bg.collider = "box"
        opts = [(k, ("Все" if k == "all" else D.CLASSES[k]["abbr"])) for k, _ in D.FILTER_OPTIONS]
        cols = {k: (D.CLASSES[k]["color"] if k != "all" else UI["cyan"]) for k, _ in D.FILTER_OPTIONS}
        self.seg = M.Segmented(opts, self.grid_root, (gx - 0.27, 0.35), 0.54, 0.042, "all", self._set_filter, cols,
                               text_scale=0.72)
        self.mine_btn = M.Btn("Только мои", self.grid_root, (gx - 0.2, 0.298), (0.14, 0.04), text_scale=0.72,
                              on_click=self._toggle_mine)
        self.sort_btn = M.Btn("", self.grid_root, (gx - 0.04, 0.298), (0.17, 0.04), text_scale=0.72,
                              on_click=self._cycle_sort)
        self.search = SearchBox(self.grid_root, (gx + 0.165, 0.298), (0.2, 0.04), self._set_query)
        self.cards_root = Entity(parent=self.grid_root)
        self.prev_btn = M.Btn("‹", self.grid_root, (gx - 0.21, -0.425), (0.06, 0.04), on_click=lambda: self._page(-1))
        self.next_btn = M.Btn("›", self.grid_root, (gx + 0.21, -0.425), (0.06, 0.04), on_click=lambda: self._page(1))
        self.page_lbl = M.label("", self.grid_root, (gx, -0.425), 0.8, UI["text_dim"], origin=(0, 0))
        # вкладки под 3D
        cx = -0.075
        self.tabs = {}
        for i, (k, n) in enumerate((("abil", "Способности"), ("skins", "Скины"), ("evo", "Эволюция"))):
            b = M.Btn(n, self.root, (cx - 0.15 + i * 0.15, -0.455), (0.145, 0.045), text_scale=0.8,
                      on_click=lambda k=k: self._set_tab(k))
            self.tabs[k] = b
        self._refresh_all()
        if open_upgrade:
            self.open_upgrade()

    # ── состояние для пересборки при смене размера окна ─────────────────
    def get_state(self):
        return {"cur": self.cur, "filter": self.filter, "only_mine": self.only_mine, "sort_i": self.sort_i,
                "query": self.search.value, "page": self.page, "tab": self.tab, "expanded": self.expanded,
                "upgrade": self.upgrade is not None}

    def set_state(self, st):
        self.cur = st["cur"]
        self.filter = st["filter"]
        self.seg.set(self.filter, notify=False)
        self.only_mine = st["only_mine"]
        self.sort_i = st["sort_i"]
        self.query = self.search.value = st["query"]
        self.page = st["page"]
        self.tab = st["tab"]
        self.expanded = st.get("expanded")
        if not st["upgrade"]:
            self.close_upgrade()
        self._refresh_all()
        if st["upgrade"] and self.upgrade is None:
            self.open_upgrade()

    # ── данные ───────────────────────────────────────────────────────────
    def _filtered(self):
        s = self.game.save
        ids = list(D.BIRD_ORDER)
        if self.filter != "all":
            ids = [i for i in ids if D.get_bird(i)["cls"] == self.filter]
        if self.only_mine:
            ids = [i for i in ids if s.owned(i)]
        if self.query:
            q = self.query.lower()
            ids = [i for i in ids if q in D.get_bird(i)["name"].lower() or q in D.get_bird(i)["sp"].lower()
                   or q in D.bird_display_name(i, True).lower()]
        key = D.SORT_OPTIONS[self.sort_i][0]

        def power(i):
            st = s.bird(i)
            if st:
                return D.compute_stats(i, st["level"], st["stars"], st["evolved"])["power"]
            return D.compute_stats(i, 1, D.start_stars(i))["power"]

        if key == "rarity":
            ids.sort(key=lambda i: (-D.get_bird(i)["wG"], not s.owned(i), D.get_bird(i)["name"]))
        elif key == "power":
            ids.sort(key=lambda i: (-power(i)))
        elif key == "level":
            ids.sort(key=lambda i: (-(s.bird(i)["level"] if s.owned(i) else 0), -D.get_bird(i)["wG"]))
        else:
            ids.sort(key=lambda i: D.get_bird(i)["name"])
        return ids

    def _set_filter(self, k):
        self.filter = k
        self.page = 0
        self._build_cards()

    def _toggle_mine(self):
        self.only_mine = not self.only_mine
        self.page = 0
        self._build_cards()

    def _cycle_sort(self):
        self.sort_i = (self.sort_i + 1) % len(D.SORT_OPTIONS)
        self._build_cards()

    def _set_query(self, q):
        self.query = q
        self.page = 0
        self._build_cards()

    def _page(self, d):
        n = max(1, math.ceil(len(self._filtered()) / self.PER_PAGE))
        self.page = (self.page + d) % n
        self._build_cards()

    def _pick(self, bid):
        self.cur = bid
        s = self.game.save
        if s.owned(bid):
            s.select(bid)
        self.game.audio.play("whoosh", 0.5)
        self._refresh_all()

    # ── построение ───────────────────────────────────────────────────────
    def _refresh_all(self):
        s = self.game.save
        st = s.bird(self.cur)
        if st:
            self.game.stage.set_bird(self.cur, st["skin"], st["evolved"])
        else:
            self.game.stage.set_bird(self.cur, 0, False)
        self.top.refresh()
        self._build_left()
        self._build_cards()
        if self.tab:
            self._build_tab()
        if self.upgrade is not None:
            self.open_upgrade()

    def _build_cards(self):
        destroy(self.cards_root)
        self.cards_root = Entity(parent=self.grid_root)
        ids = self._filtered()
        n_pages = max(1, math.ceil(len(ids) / self.PER_PAGE))
        self.page = min(self.page, n_pages - 1)
        page_ids = ids[self.page * self.PER_PAGE:(self.page + 1) * self.PER_PAGE]
        gx = self.gx
        W, H = BirdCard.W, BirdCard.H
        for k, bid in enumerate(page_ids):
            r, c = divmod(k, 4)
            x = gx - 1.5 * (W + 0.008) + c * (W + 0.008)
            y = 0.17 - r * (H + 0.012)
            BirdCard(self.cards_root, self.game, bid, (x, y), on_click=lambda b=bid: self._pick(b),
                     selected=(bid == self.cur))
        if not page_ids:
            M.label("Ничего не найдено", self.cards_root, (gx, 0.05), 0.9, UI["text_mute"], origin=(0, 0))
        M.set_text(self.page_lbl, f"Стр. {self.page + 1}/{n_pages} · птиц: {len(ids)} · открыто: "
                                  f"{len(self.game.save.owned_ids())}/{len(D.BIRDS)}")
        self.mine_btn.set_border(UI["cyan"] if self.only_mine else UI["border"], 0.9)
        self.mine_btn.set_color("#0b3b4a" if self.only_mine else UI["panel_hi"])
        self.sort_btn.set_text("Сорт: " + D.SORT_OPTIONS[self.sort_i][1])

    def _build_left(self):
        destroy(self.left)
        self.left = Entity(parent=self.root)
        g = self.game
        s = g.save
        bid = self.cur
        b = D.get_bird(bid)
        st = s.bird(bid)
        owned = st is not None
        lvl = st["level"] if owned else 1
        stars = st["stars"] if owned else D.start_stars(bid)
        evo = bool(owned and st["evolved"])
        a = ar()
        px = -a / 2 + 0.24
        P = M.Panel(self.left, (px, -0.035), (0.44, 0.85), alpha=0.86, z=0.02)
        P.bg.collider = "box"
        x0 = -0.2
        y = 0.39
        name = D.bird_display_name(bid, evo)
        nm = M.label(name, P, (x0, y), 1.75, UI["text"], bold=True)
        if M.text_width(nm) > 0.4:
            nm.scale = 1.75 * 0.4 / M.text_width(nm)
        y -= 0.06
        tx = x0
        if evo:
            c = M.Chip(D.EVO_TAG, P, (tx, y - 0.012), UI["evo_tag"], "#0b1222", h=0.028, scale=0.7)
            tx += c.w + 0.008
        if bid == "phoenix":
            gt = M.GradientTag(D.UNIQUE_TAG, P, (tx, y - 0.012), h=0.028, scale=0.7)
            tx += gt.w + 0.008
        cls = D.CLASSES[b["cls"]]
        M.Chip(cls["name"], P, (tx, y - 0.012), cls["color"], "#0b1222", h=0.028, scale=0.7)
        y -= 0.04
        M.label(f"{b['sp']} · {D.RARITIES[b['wG']]['name']}", P, (x0, y), 0.78, D.RARITIES[b["wG"]]["color"])
        y -= 0.035
        M.StarRow(P, (x0, y - 0.012), stars, 6, 0.026, 0.004, color_on=D.STARS[stars]["color"])
        M.label(D.STARS[stars]["name"], P, (x0 + 0.18, y - 0.012), 0.8, D.STARS[stars]["color"], origin=(-0.5, 0))
        y -= 0.045
        cap = D.level_cap(stars)
        if owned:
            M.label(f"Ур. {lvl} / {cap}", P, (x0, y), 0.95, UI["text"], bold=True)
            if lvl >= cap:
                txt = D.MAX_LEVEL_TEXT if lvl >= D.MAX_LEVEL else f"Кап уровня для ★{stars}"
                M.label(txt, P, (0.2, y), 0.7, UI["amber"], origin=(0.5, 0.5))
                frac = 1.0
            else:
                cost = D.level_cost(lvl)
                M.label(f"опыт {int(st['xp'])} / {cost}", P, (0.2, y), 0.7, UI["text_dim"], origin=(0.5, 0.5))
                frac = D.clamp(st["xp"] / cost, 0, 1)
            y -= 0.035
            M.Bar(P, (0, y), (0.4, 0.012), UI["xp"], value=frac, radius=0.006)
        else:
            M.label("Не открыта — купите ниже или выбейте из яйца", P, (x0, y), 0.74, UI["text_mute"])
            y -= 0.035
        y -= 0.03
        stats = D.compute_stats(bid, lvl, stars, evo)
        for key, nm2, c in (("hp", "Здоровье", UI["green"]), ("dmg", "Урон", UI["red"]), ("spd", "Скорость", UI["cyan"])):
            M.label(nm2, P, (x0, y), 0.75, UI["text_dim"])
            M.label(f"{stats[key]:.0f}" if key != "spd" else f"{stats[key]:.1f}", P, (0.2, y), 0.75, UI["text"],
                    origin=(0.5, 0.5), bold=True)
            M.Bar(P, (0.03, y - 0.012), (0.22, 0.01), c, value=D.stat_bar_fraction(key, stats[key]), radius=0.005)
            y -= 0.032
        M.label(f"Сила: {D.fmt_int(stats['power'])}", P, (x0, y), 0.8, UI["amber"], bold=True)
        fl = "летает" if D.can_fly(bid, evo) else "наземная"
        M.label(fl, P, (0.2, y), 0.72, UI["text_dim"], origin=(0.5, 0.5))
        y -= 0.045
        pas = b["passive"]
        M.label(f"Пассивка: {pas['name']}", P, (x0, y), 0.8, UI["violet"], bold=True)
        y -= 0.026
        M.label(wrap(pas["text"], 48), P, (x0, y), 0.7, UI["text_dim"])
        y -= 0.045
        sk = cls["skill"]
        M.label(f"Навык класса (C): {sk['name']}", P, (x0, y), 0.8, cls["color"], bold=True)
        y -= 0.026
        dl = wrap(sk["desc"], 48)
        M.label(dl, P, (x0, y), 0.7, UI["text_dim"])
        y -= 0.024 * (dl.count("\n") + 1) + 0.02
        if evo:
            M.label(D.evolution_line(bid), P, (x0, y), 0.72, UI["evo_tag"])
            y -= 0.03
        # кнопки
        if owned:
            M.Btn("В БОЙ", P, (0, -0.31), (0.4, 0.07), color="#0b3b4a", accent=UI["cyan"], bold=True, text_scale=1.35,
                  on_click=self._to_battle)
            ready = s.upgrade_ready(bid)
            M.Btn("ПРОКАЧКА" + ("  (!)" if ready else ""), P, (0, -0.385), (0.4, 0.055), accent=UI["amber"],
                  on_click=self.open_upgrade, text_scale=1.0, color="#2a200b" if ready else UI["panel_hi"])
        else:
            pr = D.bird_price(bid)
            pp = pr["parts"]
            M.label(f"Контент: {pr['points']} (скины {pp['skins']} · анимации {pp['anims']} · развитие {pp['dev']})",
                    P, (0, -0.255), 0.56, UI["text_mute"], origin=(0, 0))
            M.Btn(f"КУПИТЬ ЗА {D.fmt_int(pr['sp'])} {D.SP_NAME}", P, (0, -0.292), (0.4, 0.048),
                  accent=UI["violet"], bold=True, disabled=s.sp < pr["sp"], on_click=lambda: self._buy_bird("sp"))
            M.Btn(f"КУПИТЬ ЗА {D.fmt_int(pr['feathers'])} ПЕРЬЕВ", P, (0, -0.346), (0.4, 0.048),
                  accent=UI["amber"], bold=True, disabled=s.feathers < pr["feathers"],
                  on_click=lambda: self._buy_bird("feathers"))
            M.Btn("или выбить из яйца в магазине", P, (0, -0.397), (0.4, 0.04), on_click=lambda: self.game.goto("shop"),
                  text_scale=0.8)

    def _buy_bird(self, cur):
        bid = self.cur
        b = D.get_bird(bid)
        pr = D.bird_price(bid)
        what = f"{D.fmt_int(pr['sp'])} {D.SP_NAME}" if cur == "sp" else f"{D.fmt_int(pr['feathers'])} перьев"

        def go():
            ok, msg = self.game.save.buy_bird(bid, cur)
            if ok:
                self.game.save.select(bid)
                self.game.save.save()
                self.game.audio.play("buy", 0.9)
                self.game.audio.play(f"hatch{min(6, max(1, int(b['wG'])))}", 0.6)
                self.game.toast(msg, D.RARITIES[b["wG"]]["color"])
                self.game.stage.fx.burst(Vec3(0, 1, 0), D.RARITIES[b["wG"]]["color"], 30 + 8 * b["wG"], 7, 1.0, 0.16,
                                         gravity=-2)
                self._refresh_all()
            else:
                self.game.toast(msg, UI["red"])
                self.game.audio.play("error", 0.6)
        self.game.modal("Покупка птицы", f"Купить «{b['name']}» за {what}?", on_yes=go, yes="КУПИТЬ")

    def _to_battle(self):
        self.game.save.select(self.cur)
        self.game.goto("select")

    # ── вкладки ──────────────────────────────────────────────────────────
    def _set_tab(self, k):
        self.tab = None if self.tab == k else k
        self.expanded = None
        for kk, b in self.tabs.items():
            b.set_border(UI["cyan"] if kk == self.tab else UI["border"], 0.9)
        self._build_tab()

    def _build_tab(self):
        if self.tab_panel is not None:
            destroy(self.tab_panel)
            self.tab_panel = None
        if not self.tab:
            return
        self.tab_panel = Entity(parent=self.root)
        {"abil": self._tab_abil, "skins": self._tab_skins, "evo": self._tab_evo}[self.tab]()

    def _tab_abil(self):
        s = self.game.save
        bid = self.cur
        b = D.get_bird(bid)
        st = s.bird(bid)
        stars = st["stars"] if st else D.start_stars(bid)
        h = 0.36 if self.expanded is None else 0.45
        P = M.Panel(self.tab_panel, (-0.075, -0.43 + h / 2 + 0.005), (0.6, h), alpha=0.94, z=-0.05)
        P.bg.collider = "box"
        y = h / 2 - 0.03
        mods = D.bird_mods(bid, bool(st and st["evolved"]))
        dmg = D.compute_stats(bid, st["level"] if st else 1, stars, bool(st and st["evolved"]))["dmg"]
        for i in range(6):
            ab_type, ab_name = D.bird_ability(bid, i)
            ab = D.ABILITIES[ab_type]
            unlocked = D.slot_unlocked(i, stars)
            sl = D.SLOTS[i]
            row = M.Btn("", P, (0, y), (0.57, 0.042), color="#101a30" if unlocked else "#0a101e",
                        border=ab["color"] if (unlocked and self.expanded == i) else "#1e293b",
                        on_click=lambda i=i: self._expand(i), radius=0.008)
            M.label(sl["label"], P, (-0.27, y), 0.75, UI["cyan"] if unlocked else UI["text_mute"], origin=(-0.5, 0),
                    z=-0.06, bold=True)
            M.label(ab_name, P, (-0.2, y + 0.007), 0.75, UI["text"] if unlocked else UI["text_mute"], origin=(-0.5, 0),
                    z=-0.06, bold=True)
            M.label(ab["name"], P, (-0.2, y - 0.011), 0.55, ab["color"] if unlocked else UI["text_mute"],
                    origin=(-0.5, 0), z=-0.06)
            right = f"КД {D.ability_cooldown(ab_type, mods):.1f} с" if unlocked else f"откроется на ★{sl['star']}"
            if D.is_hyper(ab_type) and unlocked:
                right = "ГИПЕР · " + right
            M.label(right, P, (0.27, y), 0.62, UI["text_dim"], origin=(0.5, 0), z=-0.06)
            y -= 0.048
            if self.expanded == i:
                desc = ab["desc"]
                v = D.ability_damage(ab_type, dmg, mods)
                extra = f"Урон ≈ {v:.0f}" if ab["mult"] > 0 else ""
                if ab.get("element") == "bird":
                    el = b.get("dot")
                    extra += f" · стихия: {D.ELEMENTS[el]['name']}" if el else " · без стихии"
                M.label(wrap(desc, 70) + ("\n" + extra if extra else ""), P, (-0.27, y + 0.012), 0.62,
                        UI["text_dim"], z=-0.06)
                y -= 0.07

    def _expand(self, i):
        self.expanded = None if self.expanded == i else i
        self._build_tab()

    def _tab_skins(self):
        s = self.game.save
        bid = self.cur
        st = s.bird(bid)
        skins = D.bird_skins(bid)
        h = 0.2
        P = M.Panel(self.tab_panel, (-0.075, -0.43 + h / 2 + 0.005), (0.6, h), alpha=0.94, z=-0.05)
        P.bg.collider = "box"
        M.label("Скины", P, (-0.28, h / 2 - 0.02), 0.85, UI["cyan"], bold=True)
        cur = st["skin"] if st else 0
        n = len(skins)
        w = min(0.16, 0.56 / n - 0.01)
        sw = min(0.018, (w - 0.024) / 4.4)
        ls = 0.65 if n <= 3 else (0.55 if n == 4 else 0.48)
        for i, sk in enumerate(skins):
            x = -0.28 + w / 2 + i * (w + 0.01)
            c = D.bird_colors(bid, i, bool(st and st["evolved"]))
            M.Btn("", P, (x, -0.01), (w, 0.12), color="#101a30", border=UI["cyan"] if i == cur else "#26324a",
                  on_click=lambda i=i: self._skin(i))
            x0 = x - (4 * sw + 3 * sw * 0.25) / 2 + sw / 2
            for k, key in enumerate(("body", "wing", "belly", "accent")):
                M.ui_rect(P, (x0 + k * sw * 1.25, 0.02), (sw, sw), c[key], 1.0, 0.004, z=-0.07)
            M.label(sk["name"], P, (x, -0.02), ls, UI["text"], origin=(0, 0), z=-0.07)
            fx = ("частицы" if n > 3 else "частицы и сияние") if sk.get("particles") else ("сияние" if sk.get("glow") else "")
            if fx:
                M.label(fx, P, (x, -0.045), 0.5 if n <= 3 else 0.42, UI["amber"], origin=(0, 0), z=-0.07)
        if n == 1:
            M.label("У этой птицы один облик", P, (0.1, -0.01), 0.7, UI["text_mute"], origin=(0, 0))

    def _skin(self, i):
        s = self.game.save
        if not s.owned(self.cur):
            self.game.toast("Сначала откройте птицу", UI["red"])
            return
        s.set_skin(self.cur, i)
        st = s.bird(self.cur)
        self.game.stage.set_bird(self.cur, st["skin"], st["evolved"])
        self._build_tab()

    def _tab_evo(self):
        s = self.game.save
        bid = self.cur
        b = D.get_bird(bid)
        st = s.bird(bid)
        h = 0.24
        P = M.Panel(self.tab_panel, (-0.075, -0.43 + h / 2 + 0.005), (0.6, h), alpha=0.94, z=-0.05)
        P.bg.collider = "box"
        if not b["can_evolve"]:
            M.label("Эволюция", P, (-0.28, h / 2 - 0.02), 0.85, UI["cyan"], bold=True)
            M.label("Эта птица не эволюционирует", P, (0, 0), 0.9, UI["text_mute"], origin=(0, 0))
            return
        evo = b["evo"]
        M.label(f"Эволюция: {evo['name']}", P, (-0.28, h / 2 - 0.02), 0.9, UI["evo_tag"], bold=True)
        if st and st["evolved"]:
            M.label(D.evolution_line(bid), P, (0, 0.02), 0.95, UI["evo_tag"], origin=(0, 0), bold=True)
            M.label("Звёзды и уровни сохранены", P, (0, -0.03), 0.7, UI["text_dim"], origin=(0, 0))
            return
        M.label(f"Станет: {b['evo_text']}", P, (-0.28, 0.06), 0.72, UI["text_dim"])
        lvl = st["level"] if st else 0
        stars = st["stars"] if st else 0
        reqs = [(f"Уровень {D.EVOLVE_LEVEL}", lvl >= D.EVOLVE_LEVEL), (f"★{D.EVOLVE_STARS}", stars >= D.EVOLVE_STARS),
                ("Мутаген", s.mutagens >= 1)]
        for i, (t, ok) in enumerate(reqs):
            M.label(("+ " if ok else "· ") + t, P, (-0.28 + i * 0.16, 0.02), 0.78, UI["green"] if ok else UI["red"])
        ok, msg = D.can_evolve(bid, lvl, stars, s.mutagens, False) if st else (False, "Птица не открыта")
        btn = M.Btn("ЭВОЛЮЦИЯ", P, (0, -0.06), (0.3, 0.055), accent=UI["evo_tag"], bold=True,
                    on_click=self._evolve, disabled=not ok)
        M.label("Без сброса звёзд и уровней. Наземные начинают летать.", P, (0, -0.1), 0.6, UI["text_mute"],
                origin=(0, 0))

    def _evolve(self):
        def go():
            ok, msg = self.game.save.evolve(self.cur)
            if ok:
                self.game.audio.play("evolve", 1.0)
                self.game.audio.duck_music(0.3, 2.0)
                self.game.toast(msg, UI["evo_tag"])
                self.game.stage.fx.burst(Vec3(0, 1, 0), UI["evo_tag"], 50, 8, 1.2, 0.2, gravity=2)
                self._refresh_all()
            else:
                self.game.toast(msg, UI["red"])
        self.game.modal("Эволюция", f"Потратить Мутаген? {D.get_bird(self.cur)['evo_text'].capitalize()}.",
                        on_yes=go, yes="ЭВОЛЮЦИЯ")

    # ── прокачка ─────────────────────────────────────────────────────────
    def open_upgrade(self):
        if self.upgrade is not None:
            destroy(self.upgrade)
        s = self.game.save
        bid = self.cur
        st = s.bird(bid)
        if st is None:
            return
        self.upgrade = Entity(parent=self.root, z=-0.3)
        fullscreen_rect(self.upgrade, "#000000", 0.55, z=0.01, collider=True)
        P = M.Panel(self.upgrade, (0, -0.02), (0.82, 0.74), alpha=0.97, border=UI["amber"])
        M.label(f"ПРОКАЧКА · {D.bird_display_name(bid, st['evolved'])}", P, (-0.38, 0.34), 1.25, UI["text"], bold=True)
        M.Btn("×", P, (0.37, 0.335), (0.05, 0.045), on_click=self.close_upgrade)
        lvl, stars = st["level"], st["stars"]
        # уровни
        L = M.Panel(P, (-0.205, 0.07), (0.38, 0.42), alpha=0.6)
        M.label("УРОВЕНЬ", L, (-0.17, 0.18), 0.9, UI["cyan"], bold=True)
        cap = D.level_cap(stars)
        M.label(f"{lvl}", L, (-0.17, 0.12), 3.0, UI["text"], bold=True, origin=(-0.5, 0.5))
        M.label(f"/ {cap}  (кап для ★{stars})", L, (-0.08, 0.085), 0.8, UI["text_dim"])
        ok, msg = D.can_level_up(lvl, stars, st["xp"])
        if lvl < cap:
            cost = D.level_cost(lvl)
            M.Bar(L, (0, 0.0), (0.34, 0.014), UI["xp"], value=D.clamp(st["xp"] / cost, 0, 1))
            M.label(f"Опыт птицы: {int(st['xp'])} / {cost}", L, (-0.17, -0.025), 0.72, UI["text_dim"])
            M.label("Опыт копится в боях этой птицей", L, (-0.17, -0.055), 0.6, UI["text_mute"])
            M.Btn("ПОВЫСИТЬ УРОВЕНЬ", L, (0, -0.15), (0.32, 0.06), accent=UI["cyan"], bold=True,
                  on_click=self._level_up, disabled=not ok)
        else:
            M.label(wrap(msg, 40), L, (-0.17, -0.02), 0.7, UI["amber"])
            M.Btn(D.MAX_LEVEL_TEXT, L, (0, -0.15), (0.32, 0.06), disabled=True)
        # звёзды
        R = M.Panel(P, (0.205, 0.07), (0.38, 0.42), alpha=0.6)
        M.label("ЗВЁЗДЫ", R, (-0.17, 0.18), 0.9, UI["amber"], bold=True)
        M.StarRow(R, (-0.17, 0.13), stars, 6, 0.034, 0.005, color_on=D.STARS[stars]["color"])
        if stars < D.MAX_STARS:
            req = D.STAR_REQUIREMENTS[stars + 1]
            item = D.ITEMS[req["item"]]
            have = s.items.get(req["item"], 0)
            rows = [(f"Уровень {req['level']}", lvl >= req["level"], f"{lvl}"),
                    (f"{req['sp']} SP", s.sp >= req["sp"], D.fmt_int(s.sp)),
                    (item["name"], have >= 1, f"есть {have}")]
            y = 0.07
            M.label(f"Для ★{stars + 1} ({D.STARS[stars + 1]['name']}):", R, (-0.17, y), 0.75, UI["text"])
            for t, good, have_t in rows:
                y -= 0.035
                M.label(("+ " if good else "· ") + t, R, (-0.17, y), 0.72, UI["green"] if good else UI["red"])
                M.label(have_t, R, (0.17, y), 0.65, UI["text_dim"], origin=(0.5, 0.5))
            M.label(f"Откроет слот {D.SLOTS[stars]['label']} и кап {D.level_cap(stars + 1)} ур.", R, (-0.17, y - 0.035),
                    0.62, UI["text_mute"])
            ok2, _ = D.can_star_up(lvl, stars, s.sp, s.items)
            M.Btn(f"ПОЛУЧИТЬ ★{stars + 1}", R, (0, -0.15), (0.32, 0.06), accent=UI["amber"], bold=True,
                  on_click=self._star_up, disabled=not ok2)
        else:
            M.label("Все звёзды собраны!", R, (0, 0.0), 0.9, UI["amber"], origin=(0, 0))
        # ресурсы
        y = -0.21
        M.label("Ресурсы:", P, (-0.38, y), 0.75, UI["text_dim"])
        x = -0.27
        for iid in D.ITEM_ORDER:
            it = D.ITEMS[iid]
            c = M.Chip(f"{it['name']}: {s.items.get(iid, 0)}", P, (x, y - 0.002), it["color"], "#0b1222", h=0.026,
                       scale=0.55)
            if x + c.w > 0.385:
                x = -0.27
                y -= 0.035
                c.position = (x, y - 0.002, c.z)
            x += c.w + 0.006
        M.label(M.T(s.next_hint(bid)), P, (0, -0.32), 0.75, UI["cyan"], origin=(0, 0))
        M.Btn("Магазин", P, (0.31, -0.32), (0.13, 0.04), text_scale=0.75, on_click=lambda: self.game.goto("shop"))

    def close_upgrade(self):
        if self.upgrade is not None:
            destroy(self.upgrade)
            self.upgrade = None

    def _level_up(self):
        ok, msg = self.game.save.level_up(self.cur)
        if ok:
            self.game.audio.play("level", 1.0)
            self.game.toast(msg, UI["cyan"])
            self.game.stage.fx.burst(Vec3(0, 0.5, 0), UI["cyan"], 24, 5, 0.9, 0.15, gravity=3)
        else:
            self.game.toast(msg, UI["red"])
        self._refresh_all()

    def _star_up(self):
        ok, msg = self.game.save.star_up(self.cur)
        if ok:
            self.game.audio.play("star", 1.0)
            self.game.audio.duck_music(0.35, 1.5)
            self.game.toast(msg, UI["amber"])
            self.game.stage.fx.burst(Vec3(0, 0.8, 0), UI["amber"], 40, 7, 1.0, 0.2, gravity=2)
        else:
            self.game.toast(msg, UI["red"])
        self._refresh_all()

    def update(self, dt):
        pass

    def input(self, key):
        if key == "escape":
            if self.upgrade is not None:
                self.close_upgrade()
            elif self.search.focused:
                return
            else:
                self.game.goto("menu")
        elif key in ("scroll up", "scroll down") and self.grid_panel.bg.hovered:
            self._page(-1 if key == "scroll up" else 1)

    def destroy(self):
        destroy(self.root)


# ═══════════════════════════════════════════════════════════════════════════
#  МАГАЗИН
# ═══════════════════════════════════════════════════════════════════════════

class ShopScreen:
    def __init__(self, game):
        self.game = game
        self.root = Entity(parent=camera.ui)
        self.hatch = None
        self.sel_egg = "common"
        self.hover_egg = None
        game.stage.activate(orbit=False, offset=0.0)
        game.stage.show_nest(True)
        egg = D.EGGS[self.sel_egg]
        game.stage.egg.set_colors(egg["shell"], egg["spots"], egg["glow"], instant=True)
        game.stage.egg.set_crack(0.0)
        game.stage.egg.enabled = True
        game.stage.egg.y = 0.25
        game.audio.play_music("shop")
        # мягкое затемнение снизу и по краям — текст читается на светлой ферме
        a = ar()
        Entity(parent=self.root, model=M.gradient_mesh(max(a * 1.02, 4.0), 0.3, (0.03, 0.05, 0.09, 0.72),
                                                      (0.03, 0.05, 0.09, 0.0), horizontal=False),
               y=-0.35, z=0.06)
        self.top = TopBar(game, self.root, "МАГАЗИН", back=lambda: game.goto("menu"))
        self.ui = Entity(parent=self.root)
        self._build()

    def get_state(self):
        return {"sel_egg": self.sel_egg}

    def set_state(self, st):
        eid = st.get("sel_egg", "common")
        if eid in D.EGGS and eid != self.sel_egg:
            self._select(eid)

    def busy(self):
        return self.hatch is not None

    def _build(self):
        destroy(self.ui)
        self.ui = Entity(parent=self.root)
        s = self.game.save
        a = ar()
        # яйца — слева
        lx = -a / 2 + 0.25
        M.label("ЯЙЦА", self.ui, (lx - 0.22, 0.39), 1.1, UI["amber"], bold=True)
        self.egg_cards = {}
        for i, eid in enumerate(D.EGG_ORDER):
            egg = D.EGGS[eid]
            y = 0.3 - i * 0.135
            card = M.Btn("", self.ui, (lx, y), (0.46, 0.125), color="#0d1529",
                         border=egg["glow"] if eid == self.sel_egg else "#26324a", on_click=lambda e=eid: self._select(e),
                         radius=0.012)
            card.egg_id = eid
            self.egg_cards[eid] = card
            M.ui_rect(self.ui, (lx - 0.2, y), (0.05, 0.07), egg["shell"], 1.0, 0.025, z=-0.05)
            M.ui_rect(self.ui, (lx - 0.205, y + 0.01), (0.012, 0.012), egg["spots"], 1.0, 0.006, z=-0.06)
            M.label(egg["name"], self.ui, (lx - 0.16, y + 0.035), 0.9, UI["text"], bold=True, z=-0.05)
            M.label(egg["desc"], self.ui, (lx - 0.16, y + 0.003), 0.6, UI["text_dim"], z=-0.05)
            ws = egg["weights"]
            tot = sum(ws.values())
            odds = " · ".join(f"★{r} {ws[r] / tot * 100:.1f}%" for r in sorted(ws) if r >= 3)
            M.label(odds, self.ui, (lx - 0.16, y - 0.03), 0.52, UI["text_mute"], z=-0.05, origin=(-0.5, 0))
            M.Btn(f"{D.fmt_int(egg['price'])}", self.ui, (lx + 0.17, y + 0.033), (0.1, 0.036),
                  accent=UI["amber"], text_scale=0.7, on_click=lambda e=eid: self._buy(e),
                  disabled=s.feathers < egg["price"], z=-0.06)
        # пити — всегда видно
        pp = M.Panel(self.ui, (lx, -0.32), (0.46, 0.15), alpha=0.85)
        M.label("ГАРАНТ (общий для всех яиц)", pp, (-0.215, 0.055), 0.7, UI["cyan"], bold=True)
        for i, (r, cur, thr) in enumerate(D.pity_progress(s.pity)):
            y = 0.02 - i * 0.035
            M.label(f"★{r}", pp, (-0.215, y), 0.75, D.RARITIES[r]["color"], bold=True, origin=(-0.5, 0))
            M.Bar(pp, (0.0, y), (0.3, 0.014), D.RARITIES[r]["color"], value=cur / thr, radius=0.007)
            M.label(f"{cur}/{thr}", pp, (0.215, y), 0.65, UI["text_dim"], origin=(0.5, 0))
        # предметы — справа
        rx = a / 2 - 0.25
        M.label("ПРЕДМЕТЫ", self.ui, (rx - 0.22, 0.39), 1.1, UI["cyan"], bold=True)
        for i, iid in enumerate(D.ITEM_ORDER):
            it = D.ITEMS[iid]
            y = 0.31 - i * 0.12
            M.Panel(self.ui, (rx, y), (0.46, 0.11), alpha=0.85, border=it["color"] if iid == "mutagen" else None)
            M.ui_rect(self.ui, (rx - 0.2, y), (0.04, 0.06), it["color"], 1.0, 0.012, z=-0.03)
            M.label(it["name"], self.ui, (rx - 0.165, y + 0.03), 0.85, UI["text"], bold=True, z=-0.03)
            M.label(wrap(it["desc"], 44), self.ui, (rx - 0.165, y + 0.005), 0.55, UI["text_dim"], z=-0.03)
            M.label(f"В наличии: {s.items.get(iid, 0)}", self.ui, (rx - 0.165, y - 0.032), 0.6, UI["text_mute"], z=-0.03)
            M.Btn(f"{D.fmt_int(it['price'])}", self.ui, (rx + 0.16, y - 0.025), (0.12, 0.04), accent=UI["amber"],
                  text_scale=0.75, on_click=lambda x=iid: self._buy_item(x), disabled=s.feathers < it["price"])
        # подсказка под гнездом
        egg = D.EGGS[self.sel_egg]
        M.label(egg["name"], self.ui, (0, -0.31), 1.3, egg["glow"], origin=(0, 0), bold=True)
        M.Btn(f"ОТКРЫТЬ  ·  {D.fmt_int(egg['price'])} перьев", self.ui, (0, -0.38), (0.36, 0.065), accent=UI["amber"],
              color="#2a200b", bold=True, on_click=lambda: self._buy(self.sel_egg),
              disabled=s.feathers < egg["price"])
        M.label("Наведите на карточку — яйцо сменит цвет", self.ui, (0, -0.44), 0.62, UI["text_mute"], origin=(0, 0))
        self.top.refresh()

    def _select(self, eid):
        self.sel_egg = eid
        egg = D.EGGS[eid]
        self.game.stage.egg.set_colors(egg["shell"], egg["spots"], egg["glow"])
        self._build()

    def _buy(self, eid):
        if self.hatch is not None:
            return
        s = self.game.save
        ok, msg, res = s.buy_egg(eid)
        if not ok:
            self.game.toast(msg, UI["red"])
            self.game.audio.play("error", 0.6)
            return
        self.sel_egg = eid
        self.game.audio.play("buy", 0.8)
        s.save()
        self.ui.enabled = False
        self.hatch = HatchCinematic(self.game, self, eid, res)

    def _buy_item(self, iid):
        ok, msg = self.game.save.buy_item(iid)
        if ok:
            self.game.audio.play("buy", 0.9)
            self.game.toast(msg, D.ITEMS[iid]["color"])
            self.game.save.save()
        else:
            self.game.toast(msg, UI["red"])
            self.game.audio.play("error", 0.6)
        self._build()

    def hatch_done(self, again=False):
        if self.hatch is not None:
            self.hatch.destroy()
            self.hatch = None
        st = self.game.stage
        st.show_nest(True)
        egg = D.EGGS[self.sel_egg]
        st.egg.enabled = True
        st.egg.y = 0.25
        st.egg.rotation = (0, 0, 0)
        st.egg.set_crack(0.0)
        st.egg.set_colors(egg["shell"], egg["spots"], egg["glow"], instant=True)
        self.ui.enabled = True
        self._build()
        if again:
            self._buy(self.sel_egg)

    def update(self, dt):
        if self.hatch is not None:
            self.hatch.update(dt)
            return
        # наведение на карточку — цвет яйца
        hov = None
        for eid, c in self.egg_cards.items():
            if c.hovered:
                hov = eid
        tgt = hov or self.sel_egg
        if tgt != self.hover_egg:
            self.hover_egg = tgt
            egg = D.EGGS[tgt]
            self.game.stage.egg.set_colors(egg["shell"], egg["spots"], egg["glow"])
        # лёгкое покачивание яйца
        e = self.game.stage.egg
        e.rotation_z = math.sin(time.time() * 1.7) * 3

    def input(self, key):
        if self.hatch is not None:
            self.hatch.input(key)
            return
        if key == "escape":
            self.game.goto("menu")

    def destroy(self):
        if self.hatch is not None:
            self.hatch.destroy()
        self.game.stage.show_nest(False)
        self.game.stage.hatch_bird = None
        destroy(self.root)


class HatchCinematic:
    """Падение → тряска → трещины → вспышка → силуэт → цвет → имя/звёзды → плашка."""

    def __init__(self, game, shop, egg_id, res):
        self.game = game
        self.shop = shop
        self.egg_id = egg_id
        self.res = res
        self.t = 0.0
        self.TL = D.HATCH_TIMELINE
        self.fired = set()
        self.root = Entity(parent=camera.ui, z=-0.4)
        self.flash = fullscreen_rect(self.root, "#ffffff", 0.0, z=-0.1)
        self.skip_btn = M.Btn("Пропустить »", self.root, (ar() / 2 - 0.12, -0.44), (0.18, 0.05), on_click=self.skip,
                              text_scale=0.85)
        self.info = Entity(parent=self.root)
        self.bird = None
        self.finished = False
        st = game.stage
        self.egg = st.egg
        egg = D.EGGS[egg_id]
        self.egg.set_colors(egg["shell"], egg["spots"], egg["glow"], instant=True)
        self.egg.set_crack(0.0)
        self.egg.enabled = True
        self.egg.y = 7.0
        st.cy_t = 1.0
        st.dist_t = 5.2
        self.rarity = r = int(res["rarity"])
        self.rcol = D.RARITIES[self.rarity]["color"]
        game.audio.duck_music(max(0.12, 0.35 - 0.04 * (r - 1)), 7.0 + r)
        # чем реже птица — тем дольше нагнетание
        k = 1.0 + 0.07 * (r - 1)
        land = self.TL["land"]
        self.TL = {n_: (v if v <= land else land + (v - land) * k) for n_, v in self.TL.items()}
        self.pending = []           # (время, функция) — отложенные эффекты
        self.rays = None
        self.shake = 0.0
        self.mote_acc = 0.0
        self.confetti_acc = 0.0
        self.orbit_a = 0.0

    def _at(self, name):
        if name in self.fired:
            return False
        if self.t >= self.TL[name]:
            self.fired.add(name)
            return True
        return False

    def skip(self):
        if self.finished:
            return
        self.t = self.TL["result"]
        for k in ("drop", "land", "shake1", "crack1", "shake2", "crack2", "shake3", "crack3", "flash",
                  "silhouette", "color", "name"):
            if k not in self.fired:
                self.fired.add(k)
                self._event(k, silent=k not in ("flash",))
        self.egg.enabled = False
        if self.bird is not None:
            self.bird.set_tint(1.0)
            self.bird.scale = self.bscale

    def _event(self, k, silent=False):
        g = self.game
        st = g.stage
        if k == "land":
            if not silent:
                g.audio.play("egg_drop", 1.0)
            st.fx.burst(Vec3(0, 0.4, 0), "#8b6136", 10, 3, 0.6, 0.12, gravity=-6)
        elif k.startswith("crack"):
            n = int(k[-1])
            r = self.rarity
            self.egg.set_crack({1: 0.34, 2: 0.66, 3: 0.95}[n])
            if not silent:
                g.audio.play("crack", 0.9 + n * 0.1, pitch=0.9 + n * 0.1)
            st.fx.burst(Vec3(0, 1.2, 0), D.EGGS[self.egg_id]["shell"], 4 + n * 3, 3, 0.5, 0.08, gravity=-8)
            # редкие: из трещин уже сочится свет их цвета
            if r >= 4 and n >= (2 if r == 4 else 1):
                egg = D.EGGS[self.egg_id]
                self.egg.set_colors(egg["shell"], egg["spots"], self.rcol)
                st.fx.burst(Vec3(0, 1.2, 0), self.rcol, 3 + n * (r - 2), 2.5, 0.8, 0.07, gravity=1.5)
            if r >= 5:
                self.shake = max(self.shake, 0.15 * n)
        elif k == "flash":
            r = self.rarity
            rc = self.rcol
            self.flash.color = M.col("#ffffff" if r < 4 else D.mix_hex("#ffffff", rc, 0.35), 0.95)
            g.audio.play("shatter", 1.0)
            g.audio.play(f"hatch{r}", min(1.0, 0.7 + 0.06 * r))
            self.egg.enabled = False
            c0 = Vec3(0, 1.0, 0)
            st.fx.shards(c0, D.EGGS[self.egg_id]["shell"], 26, 0.25)
            st.fx.burst(c0, rc, 30 + 14 * (r - 1), 7 + r, 1.0 + 0.1 * r, 0.16, gravity=-2,
                        colors=[rc, "#ffffff", D.mix_hex(rc, "#ffffff", 0.5)] if r >= 3 else None)
            if r >= 2:
                st.fx.ring(Vec3(0, 0.1, 0), 2.5 + r, rc, life=0.6)
            if r >= 3:
                self.pending.append((self.t + 0.18, lambda: st.fx.ring(Vec3(0, 0.1, 0), 4.0 + r, "#ffffff", 0.7, alpha=0.7)))
                st.fx.burst(c0, "#ffffff", 10 + 4 * r, 4, 1.4, 0.06, gravity=0.5, mesh="star2d")
            if r >= 4:
                st.fx.sphere(c0, 1.2 + 0.3 * r, rc, life=0.55, alpha=0.45)
                st.fx.feathers(c0, rc, 6 + 2 * r)
                self.shake = max(self.shake, 0.6 + 0.15 * (r - 4))
            if r >= 5:
                def flash2():
                    self.flash.color = M.col(D.mix_hex("#ffffff", rc, 0.5), 0.7)
                    st.fx.ring(Vec3(0, 0.1, 0), 9.0, rc, 0.9, alpha=0.8)
                self.pending.append((self.t + 0.3, flash2))
            if r >= 6:
                for i in range(7):
                    a = i / 7 * math.tau
                    st.fx.lightning((math.cos(a) * 4.0, 9.0, math.sin(a) * 4.0), (0, 0.9, 0), rc, 0.4, 0.1, 0.9)
                self.pending.append((self.t + 0.45, lambda: [st.fx.lightning(
                    (random.uniform(-4, 4), 10.0, random.uniform(-4, 4)), (0, 0.9, 0), "#ffffff", 0.3, 0.08, 1.0)
                    for _ in range(4)]))
                self.pending.append((self.t + 0.6, lambda: st.fx.ring(Vec3(0, 0.1, 0), 12.0, "#ffffff", 1.0, alpha=0.6)))
        elif k == "silhouette":
            bid = self.res["bird"]
            bst = g.save.bird(bid)
            self.bird = M.BirdModel(bid, 0, bool(bst and bst["evolved"]), parent=st.root,
                                    particles=g.quality()["particles"] > 0.3)
            self.bird.fx_sink = st.fx
            self.bscale = 1.15 * D.get_bird(bid).get("size", 1.0)
            self.bird.scale = 0.01
            self.bird.y = 0.2
            self.bird.rotation_y = 20
            self.bird.set_tint(0.02)
            st.hatch_bird = self.bird
            h = self.bird.height * self.bscale
            hf = math.radians(camera.fov)
            vf = 2 * math.atan(math.tan(hf / 2) / max(ar(), 0.1))
            st.cy_t = 0.2 + h * 0.62
            st.dist_t = max(h * 0.62, self.bird.radius * self.bscale * 1.05, 0.7) / math.tan(vf / 2) * 1.9
            self.bh = h
            if self.rarity >= 4:
                # веер лучей за птицей
                piv = Entity(parent=st.root, billboard=True)
                rays = M.E(M.sunburst_mesh(12 + 2 * self.rarity), parent=piv, color=self.rcol, emissive=1.0,
                           alpha=0.0, fog=False)
                # обычное смешивание: на ярком фоне аддитив съедает цвет редкости
                M.make_transparent(rays)
                rays.setBin("fixed", 10)
                self.rays = (piv, rays)
                self.rays_col = D.mix_hex(self.rcol, "#ffffff", 0.2)
        elif k == "color":
            if not silent:
                g.audio.play("whoosh", 0.7)
        elif k == "name":
            self._show_name()
            if self.rarity <= 3:
                g.audio.play("star", 0.9)
        elif k == "result":
            self._show_result()

    def _show_name(self):
        bid = self.res["bird"]
        b = D.get_bird(bid)
        rc = self.rcol
        M.label(D.RARITIES[self.rarity]["name"].upper(), self.info, (0, 0.33), 1.0, rc, origin=(0, 0), bold=True)
        M.label(b["name"], self.info, (0, 0.27), 2.6, UI["text"], origin=(0, 0), bold=True)
        M.label(f"{b['sp']} · {D.CLASSES[b['cls']]['name']}", self.info, (0, 0.215), 0.9, UI["text_dim"], origin=(0, 0))
        if self.rarity >= 4:
            # светящаяся плашка редкости; у легендарных и мифических — пульсирует
            self.band_col = D.mix_hex(rc, "#000000", 0.55)
            self.band = M.ui_rect(self.info, (0, 0.33), (0.3 + 0.03 * self.rarity, 0.04), self.band_col, 0.7, 0.02,
                                  z=0.01)
            self.band_t = 0.0
        stars = D.start_stars(bid)
        self.stars = M.StarRow(self.info, (0, 0.17), 0, 6, 0.032, 0.006, origin="center",
                               color_on=D.STARS[max(1, stars)]["color"])
        self.star_target = max(1, stars)
        self.star_t = 0.0
        if bid == "phoenix":
            M.GradientTag(D.UNIQUE_TAG, self.info, (-0.07, 0.125), h=0.03, scale=0.75)

    def _show_result(self):
        r = self.res
        if r["new"]:
            txt, c = "НОВАЯ ПТИЦА!", UI["green"]
            sub = "Птица добавлена в ангар"
        else:
            txt, c = "ДУБЛИКАТ!", UI["amber"]
            sub = M.T(D.duplicate_text(r["rarity"]))
        if r.get("forced"):
            sub += f" · сработал гарант ★{r['forced']}"
        p = M.Panel(self.info, (0, -0.29), (0.6, 0.09), alpha=0.95, border=c)
        M.label(txt, p, (0, 0.017), 1.4, c, origin=(0, 0), bold=True)
        M.label(sub, p, (0, -0.025), 0.75, UI["text_dim"], origin=(0, 0))
        self.finished = True
        self.skip_btn.enabled = False
        s = self.game.save
        egg = D.EGGS[self.egg_id]
        M.Btn("ГОТОВО", self.info, (-0.2, -0.4), (0.18, 0.055), on_click=lambda: self.shop.hatch_done(False))
        M.Btn("В АНГАР", self.info, (0.0, -0.4), (0.18, 0.055), accent=UI["cyan"],
              on_click=lambda: self.game.goto("hangar", bird_id=self.res["bird"]))
        M.Btn(f"ЕЩЁ ({D.fmt_int(egg['price'])})", self.info, (0.2, -0.4), (0.18, 0.055), accent=UI["amber"],
              on_click=lambda: self.shop.hatch_done(True), disabled=s.feathers < egg["price"])
        self.shop.top.refresh()
        self.game.audio.play("coin" if not r["new"] else "victory", 0.8)

    def _rarity_fx(self, dt):
        """Эффекты, растущие с редкостью: лучи, искры, конфетти, орбита, тряска."""
        st = self.game.stage
        r = self.rarity
        t = self.t
        TL = self.TL
        due = [p for p in self.pending if p[0] <= t]
        if due:
            self.pending = [p for p in self.pending if p[0] > t]
            for _, fn in due:
                fn()
        # свет из трещин перед вспышкой
        if r >= 3 and TL["crack1"] <= t < TL["flash"]:
            self.mote_acc += dt * (4 + 5 * (r - 2)) * max(0.3, st.fx.q)
            while self.mote_acc >= 1:
                self.mote_acc -= 1
                a = random.uniform(0, math.tau)
                st.fx.mote(Vec3(math.cos(a) * 0.5, random.uniform(0.6, 1.6), math.sin(a) * 0.5),
                           random.choice([self.rcol, "#ffffff"]), 0.05, 1.2,
                           (math.cos(a) * 0.4, random.uniform(0.6, 1.4), math.sin(a) * 0.4), 0.9, mesh="star2d")
        # веер лучей
        if self.rays is not None and self.bird is not None:
            piv, rays = self.rays
            cam = camera.world_position
            c = Vec3(0, 0.2 + self.bh * 0.5, 0)
            d = c - cam
            d = d.normalized() if d.length() > 0.01 else Vec3(0, 0, 1)
            piv.position = c + d * (self.bird.radius * self.bscale + 0.6)
            k = D.clamp((t - TL["silhouette"]) / 0.6, 0, 1)
            size = (2.6 + 0.5 * r) * max(self.bh, 0.8) * (0.4 + 0.6 * smooth(k))
            rays.scale = size
            rays.rotation_z += dt * (14 + 6 * (r - 4))
            a = (0.5 + 0.1 * (r - 4)) * smooth(k) * (0.85 + 0.15 * math.sin(t * 3.0))
            M.set_color(rays, self.rays_col, a)
        # конфетти для легендарных и мифических
        if r >= 5 and TL["flash"] <= t < TL["result"] + 2.0:
            self.confetti_acc += dt * (6 if r == 5 else 10) * max(0.3, st.fx.q)
            pal = [self.rcol, "#ffffff", "#22d3ee", "#f472b6", "#a3e635", "#fbbf24"]
            while self.confetti_acc >= 1:
                self.confetti_acc -= 1
                st.fx.burst(Vec3(random.uniform(-3, 3), 5.5, random.uniform(-2.5, 1.5)), self.rcol, 3, 1.2, 2.4,
                            0.07, gravity=-2.2, up=0.2, colors=pal, mesh="feather" if random.random() < 0.3 else "box")
        # мифическая: искры кружат вокруг птицы
        if r >= 6 and self.bird is not None and t >= TL["color"]:
            self.orbit_a += dt * 3.2
            rr = self.bird.radius * self.bscale + 0.5
            for j in range(3):
                a = self.orbit_a + j * math.tau / 3
                y = 0.3 + self.bh * (0.5 + 0.35 * math.sin(self.orbit_a * 1.3 + j))
                st.fx.trail(Vec3(math.cos(a) * rr, y, math.sin(a) * rr), self.rcol if j else "#ffffff", 0.09, 0.45)
        # тряска камеры
        if self.shake > 0:
            st.cy += random.uniform(-1, 1) * self.shake * 0.08
            st.yaw += random.uniform(-1, 1) * self.shake * 1.2
            self.shake = max(0.0, self.shake - dt * 1.6)
        # пульс плашки редкости
        if getattr(self, "band", None) is not None:
            self.band_t += dt
            w = 0.5 + 0.5 * math.sin(self.band_t * (5 if r >= 6 else 3))
            M.set_color(self.band, D.mix_hex(self.band_col, self.rcol, (0.15 if r >= 5 else 0.05) * w), 0.72)

    def update(self, dt):
        self.t += dt
        TL = self.TL
        st = self.game.stage
        for k in ("land", "crack1", "crack2", "crack3", "flash", "silhouette", "color", "name", "result"):
            if self._at(k):
                self._event(k)
        self._rarity_fx(dt)
        t = self.t
        # падение с отскоком
        if t < TL["land"]:
            k = t / TL["land"]
            self.egg.y = 0.25 + 6.75 * (1 - k * k)
        elif t < TL["land"] + 0.15:
            k = (t - TL["land"]) / 0.15
            self.egg.y = 0.25 + math.sin(k * math.pi) * 0.25
        elif self.egg.enabled:
            self.egg.y = 0.25
        # тряска (сильнее с каждой фазой)
        amp = 0.0
        for i, name in enumerate(("shake1", "shake2", "shake3")):
            s0 = TL[name]
            s1 = TL[("crack1", "crack2", "crack3")[i]] + 0.15
            if s0 <= t < s1:
                amp = 6 + i * 6
        if t >= TL["crack3"] and t < TL["flash"]:
            amp = 18 + (t - TL["crack3"]) * 40
        if self.egg.enabled:
            self.egg.rotation_z = math.sin(t * 38) * amp
            self.egg.rotation_x = math.sin(t * 31 + 1) * amp * 0.5
        # вспышка
        c = self.flash.color
        if c[3] > 0:
            self.flash.color = Color(1, 1, 1, max(0.0, c[3] - dt * 2.2))
        # силуэт → цвет
        if self.bird is not None:
            if t < TL["color"]:
                k = D.clamp((t - TL["silhouette"]) / 0.4, 0, 1)
                self.bird.scale = max(0.01, self.bscale * ease_out_back(k))
                self.bird.set_tint(0.02)
            else:
                k = D.clamp((t - TL["color"]) / 0.6, 0, 1)
                self.bird.set_tint(0.02 + 0.98 * smooth(k))
                self.bird.scale = self.bscale
            self.bird.rotation_y += dt * 25
        # звёзды по одной
        if hasattr(self, "stars") and self.stars is not None:
            self.star_t += dt
            n = min(self.star_target, int(self.star_t / 0.12) + 1)
            self.stars.set(n)

    def input(self, key):
        if key in ("space", "enter") and not self.finished:
            self.skip()
        elif key == "escape" and self.finished:
            self.shop.hatch_done(False)

    def destroy(self):
        st = self.game.stage
        if self.rays is not None:
            destroy(self.rays[0])
            self.rays = None
        if self.bird is not None:
            destroy(self.bird)
            self.bird = None
        st.hatch_bird = None
        destroy(self.root)


# ═══════════════════════════════════════════════════════════════════════════
#  ПОСТЕРЫ КАРТ (процедурно, PIL)
# ═══════════════════════════════════════════════════════════════════════════

_POSTERS = {}


def _rgb(h):
    return tuple(int(round(v * 255)) for v in D.hex_to_rgb(h))


def _mix(c1, c2, k):
    a, b = _rgb(c1), _rgb(c2)
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def _shade(c, k):
    return _rgb(D.shade(c, k))


def map_poster(map_id, W=176, H=352):
    """Вертикальный постер карты: небо, силуэты, земля — по теме карты."""
    if map_id in _POSTERS:
        return _POSTERS[map_id]
    from PIL import Image, ImageDraw, ImageFilter
    m = D.MAPS[map_id]
    rng = random.Random(hash(map_id) & 0xffff)
    img = Image.new("RGB", (W, H))
    dr = ImageDraw.Draw(img)
    hy = int(H * 0.6)
    for y in range(hy + 1):
        dr.line([(0, y), (W, y)], fill=_mix(m["sky_top"], m["sky_bottom"], (y / hy) ** 1.2))
    g0 = m["ground"]
    for y in range(hy, H):
        dr.line([(0, y), (W, y)], fill=_mix(D.shade(g0, 0.05), D.shade(g0, -0.35), (y - hy) / (H - hy)))
    t = m.get("time", "day")
    if t == "night":
        for _ in range(70):
            x, y = rng.randint(0, W), rng.randint(0, hy - 40)
            dr.point((x, y), fill=(255, 255, 255))
        dr.ellipse([W * 0.55, 40, W * 0.55 + 62, 102], fill=(236, 240, 255))
        dr.ellipse([W * 0.55 + 14, 48, W * 0.55 + 70, 104], fill=_mix(m["sky_top"], m["sky_bottom"], 0.15))
    elif t in ("day", "sunset"):
        sx, sy = (W * 0.72, hy - 70) if t == "sunset" else (W * 0.25, 60)
        for r_, a_ in ((46, 0.15), (30, 0.3), (18, 1.0)):
            c = _mix(m["sky_bottom"], "#fff7d6", a_)
            dr.ellipse([sx - r_, sy - r_, sx + r_, sy + r_], fill=c)
    sil = _shade(m["sky_bottom"], -0.55)
    sil2 = _shade(m["sky_bottom"], -0.35)
    pal = m.get("palette", ["#64748b"])
    if map_id == "city":
        x = -6
        while x < W:
            w = rng.randint(18, 34)
            h = rng.randint(60, 190)
            c = _shade(rng.choice(pal), -0.45)
            dr.rectangle([x, hy - h, x + w, hy], fill=c)
            for wy in range(hy - h + 8, hy - 6, 10):
                for wx in range(x + 4, x + w - 4, 7):
                    if rng.random() < 0.45:
                        dr.rectangle([wx, wy, wx + 3, wy + 4], fill=(253, 230, 138))
            x += w + rng.randint(1, 4)
        dr.polygon([(W * 0.5 - 6, hy), (W * 0.5 + 6, hy), (W * 0.5 + 3, hy - 60), (W * 0.5 - 3, hy - 60)],
                   fill=(214, 170, 60))
        dr.ellipse([W * 0.5 - 14, hy - 82, W * 0.5 + 14, hy - 56], fill=(234, 190, 70))
    elif map_id in ("canyon",):
        for i in range(5):
            cx = rng.randint(-20, W + 20)
            w = rng.randint(40, 90)
            h = rng.randint(40, 120)
            dr.polygon([(cx - w, hy), (cx - w * 0.7, hy - h), (cx + w * 0.7, hy - h), (cx + w, hy)],
                       fill=_shade(rng.choice(pal), -0.15 - i * 0.05))
            dr.rectangle([cx - w * 0.7, hy - h, cx + w * 0.7, hy - h + 4], fill=_shade(pal[0], 0.15))
        for px in (30, 140):
            dr.line([(px, hy + 20), (px + 6, hy - 50)], fill=(110, 80, 40), width=4)
            for a in range(6):
                ang = a / 6 * math.tau
                dr.line([(px + 6, hy - 50), (px + 6 + math.cos(ang) * 26, hy - 50 + math.sin(ang) * 10 + 8)],
                        fill=(46, 120, 50), width=5)
    elif map_id == "night":
        for i in range(16):
            x = rng.randint(-10, W + 10)
            h = rng.randint(80, 200)
            w = h * 0.34
            dr.polygon([(x - w / 2, hy + 10), (x, hy - h), (x + w / 2, hy + 10)], fill=_shade("#14281f", -0.2 - rng.random() * 0.2))
        for _ in range(26):
            x, y = rng.randint(0, W), rng.randint(hy - 120, H - 20)
            dr.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(190, 242, 100))
        for x in (40, 120):
            dr.rectangle([x - 2, hy + 30, x + 2, hy + 44], fill=(220, 220, 240))
            dr.pieslice([x - 14, hy + 20, x + 14, hy + 44], 180, 360, fill=(217, 70, 239))
    elif map_id == "depot":
        for i in range(4):
            y = hy + 18 + i * 26
            dr.line([(0, y), (W, y - 6)], fill=(120, 113, 108), width=3)
        for j, c in enumerate(("#1d4ed8", "#b91c1c", "#15803d")):
            y = hy + 8 + j * 28
            x = -20 + j * 30
            dr.rectangle([x, y - 34, x + 120, y], fill=_rgb(c))
            for wx in range(x + 8, x + 110, 16):
                dr.rectangle([wx, y - 28, wx + 9, y - 18], fill=(250, 240, 190))
        for x in (24, 92, 160):
            dr.rectangle([x, hy - 110, x + 3, hy], fill=(60, 60, 70))
            dr.ellipse([x - 5, hy - 118, x + 8, hy - 106], fill=(253, 230, 138))
        dr.rectangle([W * 0.3, hy - 70, W * 0.95, hy], fill=_shade("#a8a29e", -0.3))
        dr.polygon([(W * 0.28, hy - 70), (W * 0.62, hy - 100), (W * 0.97, hy - 70)], fill=_shade("#7c2d12", -0.2))
    elif map_id == "lake":
        dr.ellipse([-40, hy + 10, W + 40, H - 30], fill=_rgb("#7a9cb8"))
        for _ in range(10):
            y = rng.randint(hy + 20, H - 50)
            x = rng.randint(0, W - 40)
            dr.line([(x, y), (x + 30, y)], fill=(210, 225, 240), width=1)
        for (x, h) in ((40, 170), (140, 150)):
            dr.polygon([(x - 16, hy + 10), (x, hy - h), (x + 16, hy + 10)], outline=(40, 48, 60), width=3)
            dr.line([(x - 26, hy - h + 22), (x + 26, hy - h + 22)], fill=(40, 48, 60), width=3)
        dr.line([(14, hy - 148), (166, hy - 128)], fill=(30, 35, 45), width=1)
        for i in range(10):
            x = rng.randint(0, W)
            dr.ellipse([x - 12, hy - 30, x + 12, hy + 6], fill=_shade("#3f5a3a", -0.2))
    elif map_id == "mirage":
        for (x, w, h) in ((10, 60, 70), (70, 50, 100), (120, 56, 60)):
            dr.rectangle([x, hy - h, x + w, hy], fill=_shade("#d6b98c", -0.15))
            for ax in range(x + 8, x + w - 10, 16):
                dr.pieslice([ax, hy - 30, ax + 12, hy - 6], 180, 360, fill=_shade("#7c5c3a", -0.3))
                dr.rectangle([ax, hy - 18, ax + 12, hy], fill=_shade("#7c5c3a", -0.3))
        dr.pieslice([62, hy - 160, 128, hy - 80], 180, 360, fill=(56, 120, 160))
        dr.rectangle([93, hy - 186, 97, hy - 150], fill=(214, 170, 60))
        dr.line([(150, hy + 10), (156, hy - 60)], fill=(110, 80, 40), width=4)
        for a in range(6):
            ang = a / 6 * math.tau
            dr.line([(156, hy - 60), (156 + math.cos(ang) * 24, hy - 60 + math.sin(ang) * 9 + 7)], fill=(46, 120, 50),
                    width=5)
    elif map_id == "pump":
        for (x, w, h) in ((0, 50, 40), (130, 46, 50)):
            dr.rectangle([x, hy - h, x + w, hy], fill=_shade("#9ca3af", -0.35))
        cx = W / 2
        for lx in (-22, 22):
            dr.line([(cx + lx, hy), (cx + lx * 0.6, hy - 120)], fill=(70, 70, 80), width=4)
        dr.line([(cx - 20, hy - 60), (cx + 20, hy - 90)], fill=(70, 70, 80), width=2)
        dr.line([(cx + 20, hy - 60), (cx - 20, hy - 90)], fill=(70, 70, 80), width=2)
        dr.rounded_rectangle([cx - 34, hy - 180, cx + 34, hy - 118], 10, fill=(96, 165, 250))
        dr.polygon([(cx - 38, hy - 180), (cx, hy - 205), (cx + 38, hy - 180)], fill=(71, 85, 105))
    elif map_id == "crossing":
        dr.polygon([(W * 0.35, H), (W * 0.45, hy), (W * 0.58, hy), (W * 0.75, H)], fill=_rgb("#3b7a9a"))
        dr.arc([W * 0.22, hy + 30, W * 0.82, hy + 130], 180, 360, fill=(168, 162, 158), width=10)
        dr.rectangle([W * 0.2, hy + 70, W * 0.84, hy + 80], fill=(168, 162, 158))
        for i in range(6):
            x = W * 0.3 + i * 16
            dr.line([(x, hy + 4), (x + 8, hy - 18)], fill=(71, 85, 105), width=2)
        dr.rectangle([W * 0.28, hy + 2, W * 0.75, hy + 6], fill=(71, 85, 105))
        for _ in range(12):
            x = rng.randint(0, W)
            dr.ellipse([x - 14, hy - 40, x + 14, hy - 6], fill=_shade("#4d7c0f", -0.2))
    elif map_id == "heatline":
        for (x, w, h) in ((-10, 60, 130), (60, 50, 160), (118, 70, 120)):
            dr.rectangle([x, hy - h, x + w, hy], fill=_shade("#cbd5e1", -0.35))
            for wy in range(hy - h + 8, hy - 8, 12):
                for wx in range(x + 5, x + w - 5, 10):
                    dr.rectangle([wx, wy, wx + 5, wy + 6], fill=(253, 230, 138) if rng.random() < 0.3 else (71, 85, 105))
        dr.rectangle([140, hy - 210, 150, hy - 100], fill=(240, 240, 240))
        for k in range(4):
            dr.rectangle([140, hy - 210 + k * 28, 150, hy - 196 + k * 28], fill=(220, 38, 38))
        for y in (hy + 22, hy + 34):
            dr.line([(0, y), (W, y)], fill=(148, 163, 184), width=5)
        dr.line([(70, hy + 22), (70, hy - 30), (110, hy - 30), (110, hy + 22)], fill=(148, 163, 184), width=5)
        for _ in range(60):
            x, y = rng.randint(0, W), rng.randint(0, H)
            dr.ellipse([x - 1, y - 1, x + 1, y + 1], fill=(255, 255, 255))
    elif map_id == "harbor":
        # море справа, причал, кран, контейнеры, маяк
        dr.polygon([(W * 0.48, hy), (W, hy), (W, H), (W * 0.62, H)], fill=_rgb("#1e5a7a"))
        for _ in range(14):
            y = rng.randint(hy + 6, H - 40)
            x = rng.randint(int(W * 0.6), W - 20)
            dr.line([(x, y), (x + 18, y)], fill=(253, 186, 116), width=1)
        dr.polygon([(W * 0.42, hy + 4), (W * 0.56, hy + 4), (W * 0.7, H), (W * 0.5, H)], fill=(120, 84, 52))
        for i, c in enumerate(("#b91c1c", "#1d4ed8", "#15803d", "#c2410c", "#0f766e", "#6d28d9")):
            row, k = divmod(i, 3)
            x = 4 + k * 26
            y = hy + 10 - row * 22
            dr.rectangle([x, y - 20, x + 24, y], fill=_shade(c, -0.15))
            for rx in range(x + 3, x + 22, 4):
                dr.line([(rx, y - 18), (rx, y - 2)], fill=_shade(c, -0.35))
        cx = W * 0.62
        dr.line([(cx, hy + 6), (cx, hy - 150)], fill=(250, 204, 21), width=5)
        dr.line([(cx + 30, hy + 6), (cx + 30, hy - 150)], fill=(250, 204, 21), width=5)
        dr.rectangle([cx - 50, hy - 158, cx + 80, hy - 148], fill=(250, 204, 21))
        dr.line([(cx - 20, hy - 148), (cx - 20, hy - 90)], fill=(40, 40, 50), width=1)
        dr.rectangle([cx - 30, hy - 92, cx - 10, hy - 80], fill=(29, 78, 216))
        lx = W - 22
        dr.polygon([(lx - 9, hy), (lx + 9, hy), (lx + 5, hy - 120), (lx - 5, hy - 120)], fill=(241, 245, 249))
        for k in range(3):
            y0 = hy - 30 - k * 34
            dr.polygon([(lx - 8, y0), (lx + 8, y0), (lx + 7.5, y0 - 12), (lx - 7.5, y0 - 12)], fill=(220, 38, 38))
        dr.rectangle([lx - 7, hy - 134, lx + 7, hy - 120], fill=(253, 224, 71))
        for _ in range(5):
            x, y = rng.randint(10, W - 10), rng.randint(40, hy - 120)
            dr.arc([x - 6, y - 3, x, y + 3], 200, 340, fill=(30, 30, 40), width=2)
            dr.arc([x, y - 3, x + 6, y + 3], 200, 340, fill=(30, 30, 40), width=2)
    else:
        for i in range(6):
            x = rng.randint(0, W)
            dr.rectangle([x, hy - rng.randint(30, 120), x + 24, hy], fill=sil)
    # дымка у горизонта и виньетка
    haze = Image.new("RGB", (W, H), _rgb(m.get("fog", m["sky_bottom"])))
    mask = Image.new("L", (W, H), 0)
    md_ = ImageDraw.Draw(mask)
    for y in range(H):
        k = max(0.0, 1.0 - abs(y - hy) / 70.0) * 0.35
        md_.line([(0, y), (W, y)], fill=int(255 * k))
    img = Image.composite(haze, img, mask)
    shade = Image.new("RGB", (W, H), (6, 9, 18))
    vm = Image.new("L", (W, H), 0)
    vd = ImageDraw.Draw(vm)
    for y in range(H):
        k = max(0.0, (y - H * 0.62) / (H * 0.38)) ** 1.3 * 0.92
        vd.line([(0, y), (W, y)], fill=int(255 * k))
    img = Image.composite(shade, img, vm).filter(ImageFilter.SMOOTH)
    tex = Texture(img)
    tex.filtering = True
    _POSTERS[map_id] = tex
    del sil2
    return tex


# ═══════════════════════════════════════════════════════════════════════════
#  ЭКРАН «ИГРАТЬ» (раскладка по мотивам меню подбора CS2)
# ═══════════════════════════════════════════════════════════════════════════

class PlayScreen:
    """Категории сверху, под-режимы, слева — описание/статус/сложность/птица,
    справа — вертикальные постеры карт с галочками, внизу справа — «В БОЙ» (сразу в бой)."""

    def __init__(self, game, **kw):
        self.game = game
        s = game.save
        self.root = Entity(parent=camera.ui)
        game.stage.activate(orbit=False, offset=0.0)
        game.stage.deactivate()
        game.stage.root.enabled = True
        game.stage.offset_t = 0.0
        last = s.last
        self.cat = last.get("cat") if last.get("cat") in D.CATEGORY_BY_ID else "casual"
        mode = last.get("mode")
        cat_modes = D.CATEGORY_BY_ID[self.cat]["modes"]
        self.mode = mode if mode in cat_modes else cat_modes[0]
        self.diff = last.get("difficulty", "normal") if last.get("difficulty") in D.DIFFICULTIES else "normal"
        self._launching = False
        self._tick_t = 0.0
        game.audio.play_music("menu")
        fullscreen_rect(self.root, UI["bg"], 0.78, z=0.1)
        self.top = TopBar(game, self.root, "ИГРАТЬ", back=self._back)
        self.ui = Entity(parent=self.root)
        self._build()

    # ── состояние для пересборки при смене размера окна ─────────────────
    def get_state(self):
        return {"cat": self.cat, "mode": self.mode, "diff": self.diff}

    def set_state(self, st):
        self.cat, self.mode, self.diff = st["cat"], st["mode"], st["diff"]
        self._build()

    def busy(self):
        return self._launching

    # ── данные ───────────────────────────────────────────────────────────
    def _locked(self):
        return bool(D.CATEGORY_BY_ID[self.cat].get("hyper")) and not self.game.save.hyper_active()

    def _maps(self):
        return D.maps_for_mode(self.mode)

    def _selected(self):
        sel = self.game.save.selected_maps(self.mode)
        return [m for m in self._maps() if m in sel]

    # ── построение ───────────────────────────────────────────────────────
    def _build(self):
        destroy(self.ui)
        self.ui = Entity(parent=self.root)
        a = ar()
        g = self.game
        s = g.save
        self.top.refresh()
        x0 = -a / 2 + 0.03
        # категории (как вкладки CS2)
        cx = x0
        for c in D.MODE_CATEGORIES:
            sel = c["id"] == self.cat
            name = c["name"] + ("  " + M.T("⚡") if c.get("hyper") else "")
            lbl = M.label(name, self.ui, (cx, 0.385), 1.15, UI["text"] if sel else UI["text_mute"], origin=(-0.5, 0),
                          bold=True, z=-0.03)
            w = M.text_width(lbl)
            b = M.Btn("", self.ui, (cx + w / 2, 0.385), (w + 0.02, 0.05), color=UI["bg"], border=False, sound="click",
                      on_click=lambda k=c["id"]: self._set_cat(k), z=-0.01)
            b.color = M.col(UI["bg"], 0.0)
            b.highlight_color = M.col("#ffffff", 0.05)
            b.pressed_color = M.col("#ffffff", 0.08)
            if sel:
                M.ui_rect(self.ui, (cx + w / 2, 0.357), (w, 0.004), UI["cyan"], 1.0, z=-0.03)
            cx += w + 0.05
        M.ui_rect(self.ui, (0, 0.352), (a, 0.0015), UI["border"], 0.7, z=-0.02)
        # под-режимы
        cat = D.CATEGORY_BY_ID[self.cat]
        mx = x0
        many = len(cat["modes"]) > 5
        txts = [D.MODES[mid]["short" if many else "name"] for mid in cat["modes"]]
        ws = [max(0.12 if many else 0.16, len(M.T(t)) * 0.0135 + 0.04) for t in txts]
        avail = a - 0.06 - 0.008 * (len(ws) - 1)
        k = min(1.0, avail / max(1e-6, sum(ws)))
        for mid, lbl_txt, w in zip(cat["modes"], txts, ws):
            w *= k
            sel = mid == self.mode
            M.Btn(lbl_txt, self.ui, (mx + w / 2, 0.315), (w, 0.044), color="#0b2a3a" if sel else UI["panel_hi"],
                  border=UI["cyan"] if sel else UI["border"], text_scale=0.8 * max(0.75, k), bold=sel,
                  on_click=lambda m=mid: self._set_mode(m))
            mx += w + 0.008
        # ── левая колонка
        lw = 0.44
        lx = x0 + lw / 2
        md = D.MODES[self.mode]
        P = M.Panel(self.ui, (lx, 0.155), (lw, 0.26), alpha=0.9)
        M.label(md["name"].upper(), P, (-lw / 2 + 0.018, 0.112), 1.25, UI["text"], bold=True)
        M.label(wrap(md["desc"], 46), P, (-lw / 2 + 0.018, 0.075), 0.66, UI["text_dim"])
        rows = []
        if md.get("teams"):
            n = md["players"] // 2
            rows.append(("Формат", f"{n} × {n}"))
        elif D.mode_base(self.mode) == "waves":
            rows.append(("Формат", "1 против волн"))
        else:
            rows.append(("Птиц", str(md["players"])))
        if md.get("rounds"):
            rows.append(("Раунды", f"до {md['rounds']} побед" + (" · смена сторон" if md.get("halftime") else "")))
        if md.get("hotspot"):
            rows.append(("Время", D.fmt_time(md["time_limit"]) + " · возрождение 5 с"))
        if md.get("no_flight"):
            rows.append(("Правило", "Полёты запрещены"))
        rows.append(("Награда", f"{md['reward_base']} + {md['win_bonus']} за победу"))
        for i, (k, v) in enumerate(rows):
            y = -0.035 - i * 0.026
            M.label(k, P, (-lw / 2 + 0.018, y), 0.62, UI["text_mute"])
            M.label(v, P, (-lw / 2 + 0.11, y), 0.64, UI["text"])
        # статус: Hyper / звание / сложность
        Q = M.Panel(self.ui, (lx, -0.09), (lw, 0.2), alpha=0.9,
                    border=D.HYPER["color"] if self.cat == "competitive" else None)
        self.hyper_lbl = None
        if self.cat == "competitive":
            hc = D.HYPER["color"]
            M.label(M.T("⚡ ") + D.HYPER["name"].upper(), Q, (-lw / 2 + 0.018, 0.078), 0.85, hc, bold=True,
                    origin=(-0.5, 0))
            self.hyper_lbl = M.label("", Q, (lw / 2 - 0.018, 0.078), 0.72, UI["text"], origin=(0.5, 0))
            price = D.fmt_int(D.HYPER["price"])
            if s.hyper_active():
                M.Btn(f"Продлить на 1 час · {price} перьев", Q, (0, 0.038), (lw - 0.036, 0.036), text_scale=0.66,
                      accent=hc, on_click=self._buy_hyper)
            else:
                M.Btn(f"КУПИТЬ НА 1 ЧАС · {price} перьев", Q, (0, 0.038), (lw - 0.036, 0.04), text_scale=0.72,
                      accent=hc, color="#2a240b", bold=True, on_click=self._buy_hyper,
                      disabled=s.feathers < D.HYPER["price"])
            M.ui_rect(Q, (0, 0.008), (lw - 0.036, 0.0015), UI["border"], 0.7, z=-0.01)
            rs = s.rank_state(self.mode)
            if md.get("ranked") == "elo":
                name, c, sub = D.elo_info(rs)
                head = "РЕЙТИНГ ПРЕМЬЕРА"
            else:
                name, c, sub = D.rank_info(rs)
                head = f"ЗВАНИЕ · {md['short'].upper()}"
            M.label(head, Q, (-lw / 2 + 0.018, -0.012), 0.6, UI["text_mute"], bold=True, origin=(-0.5, 0))
            M.ui_rect(Q, (-lw / 2 + 0.03, -0.045), (0.022, 0.022), c, 1.0, 0.004, z=-0.01)
            M.label(name, Q, (-lw / 2 + 0.05, -0.045), 1.0, c, origin=(-0.5, 0), bold=True)
            M.label(sub, Q, (lw / 2 - 0.018, -0.045), 0.62, UI["text_dim"], origin=(0.5, 0))
            dk = s.ranked_difficulty(self.mode) or "normal"
            dd = D.DIFFICULTIES[dk]
            M.label(f"Соперники по {'рейтингу' if md.get('ranked') == 'elo' else 'званию'}:", Q,
                    (-lw / 2 + 0.018, -0.078), 0.58, UI["text_mute"], origin=(-0.5, 0))
            M.label(dd["name"], Q, (lw / 2 - 0.018, -0.078), 0.62, dd["color"], origin=(0.5, 0), bold=True)
            self._tick_hyper()
        else:
            M.label("СЛОЖНОСТЬ БОТОВ", Q, (-lw / 2 + 0.018, 0.083), 0.75, UI["cyan"], bold=True)
            opts = [(k, D.DIFFICULTIES[k]["name"]) for k in D.DIFF_ORDER]
            cols = {k: D.DIFFICULTIES[k]["color"] for k in D.DIFF_ORDER}
            M.Segmented(opts, Q, (-lw / 2 + 0.018, 0.035), lw - 0.036, 0.045, self.diff, self._set_diff, cols,
                        text_scale=0.8)
            d = D.DIFFICULTIES[self.diff]
            M.label(f"Боты: здоровье x{d['bot_hp']:.2f}, урон x{d['bot_dmg']:.2f}", Q, (-lw / 2 + 0.018, -0.01), 0.6,
                    UI["text_dim"])
            M.label(f"Награды x{d['reward']:.1f}", Q, (-lw / 2 + 0.018, -0.035), 0.6, UI["amber"])
            if self.cat == "casual":
                M.label("Хаос: перьепады, аптечный дождь, метеориты…", Q, (-lw / 2 + 0.018, -0.065), 0.56,
                        UI["magenta"])
            else:
                M.label("Без влияния на звание — просто тренировка.", Q, (-lw / 2 + 0.018, -0.065), 0.56,
                        UI["text_mute"])
        # птица игрока
        bid = s.selected
        st = s.bird(bid)
        B = M.Panel(self.ui, (lx, -0.31), (lw, 0.19), alpha=0.9, border=UI["cyan"])
        Entity(parent=B, model="quad", texture=g.preview(bid, st["evolved"]), scale=0.15, x=-lw / 2 + 0.09, z=-0.01)
        M.label(D.bird_display_name(bid, st["evolved"]), B, (-lw / 2 + 0.175, 0.07), 1.05, UI["text"], bold=True)
        cls = D.CLASSES[D.get_bird(bid)["cls"]]
        M.label(cls["name"], B, (-lw / 2 + 0.175, 0.035), 0.7, cls["color"])
        M.StarRow(B, (-lw / 2 + 0.175, 0.005), st["stars"], 6, 0.018, 0.003, color_on=D.STARS[st["stars"]]["color"])
        M.label(f"Ур. {st['level']}", B, (-lw / 2 + 0.315, 0.005), 0.7, UI["text_dim"], origin=(-0.5, 0))
        if md.get("no_flight") and D.can_fly(bid, st["evolved"]):
            M.label("Здесь ваша птица ходит пешком", B, (-lw / 2 + 0.175, -0.03), 0.56, UI["amber"])
        elif md.get("no_flight"):
            M.label("Нелетающая птица — бонус режима!", B, (-lw / 2 + 0.175, -0.03), 0.56, UI["green"])
        M.Btn("Сменить птицу", B, (-lw / 2 + 0.25, -0.065), (0.15, 0.038), text_scale=0.66,
              on_click=lambda: g.goto("hangar"))
        # ── справа: карты
        rx0 = x0 + lw + 0.03
        rx1 = a / 2 - 0.03
        rw = rx1 - rx0
        maps = self._maps()
        sel = self._selected()
        hl = M.label("КАРТЫ", self.ui, (rx0, 0.25), 0.95, UI["cyan"], bold=True, origin=(-0.5, 0))
        M.label(f"выбрано {len(sel)} из {len(maps)} · бой на случайной из отмеченных", self.ui,
                (rx0 + M.text_width(hl) + 0.015, 0.25), 0.66, UI["text_dim"], origin=(-0.5, 0))
        M.Btn("Все", self.ui, (rx1 - 0.16, 0.25), (0.07, 0.034), text_scale=0.66, on_click=self._all_maps)
        M.Btn("Сбросить", self.ui, (rx1 - 0.055, 0.25), (0.11, 0.034), text_scale=0.66, on_click=self._clear_maps)
        top_y, bot_y = 0.225, -0.32
        avail_h = top_y - bot_y
        n = max(1, len(maps))
        cols = n
        while cols > 1 and (rw - 0.012 * (cols - 1)) / cols < 0.125:
            cols -= 1
        rows_n = math.ceil(n / cols)
        cw = min(0.21, (rw - 0.012 * (cols - 1)) / cols)
        ch = min(cw * 2.5, (avail_h - 0.012 * (rows_n - 1)) / rows_n)
        cw = min(cw, ch * 0.62) if rows_n > 1 else cw
        total_w = cols * cw + (cols - 1) * 0.012
        sx = rx0 + (rw - total_w) / 2
        locked = self._locked()
        self.cards = {}
        for i, mp in enumerate(maps):
            r_, c_ = divmod(i, cols)
            x = sx + cw / 2 + c_ * (cw + 0.012)
            y = top_y - ch / 2 - r_ * (ch + 0.012)
            self._map_card(mp, x, y, cw, ch, mp in sel, locked)
        # ── низ справа: кнопка
        self.go_btn = None
        if locked:
            txt, dis = "НУЖЕН HYPER BIRD", True
        elif not sel:
            txt, dis = "ОТМЕТЬТЕ КАРТУ", True
        else:
            txt, dis = "В БОЙ", False
        self.go_btn = M.Btn(txt, self.ui, (rx1 - 0.17, -0.41), (0.34, 0.085), color="#14532d", accent=UI["green"],
                            bold=True, text_scale=1.6 if not dis else 1.0, on_click=self._go, disabled=dis)
        diff_name = D.DIFFICULTIES[s.ranked_difficulty(self.mode) or self.diff]["name"]
        summary = f"{md['name']} · карт: {len(sel)} · {diff_name}"
        M.label(summary, self.ui, (rx1 - 0.36, -0.41), 0.75, UI["text_dim"], origin=(0.5, 0))

    def _map_card(self, mp, x, y, w, h, on, locked):
        m = D.MAPS[mp]
        root = Entity(parent=self.ui, position=(x, y, -0.02))
        btn = M.Btn("", root, (0, 0), (w, h), color="#0d1529", radius=0.01,
                    border=UI["cyan"] if on and not locked else "#26324a",
                    on_click=lambda: self._toggle_map(mp), sound="click", z=0.0)
        img = Entity(parent=root, model="quad", texture=map_poster(mp), scale=(w - 0.008, h - 0.008), z=-0.01)
        if not on or locked:
            img.color = M.col("#5a6478" if not locked else "#3a4152")
        nm = M.label(m["name"], root, (-w / 2 + 0.012, -h / 2 + 0.05), 0.8, UI["text"], z=-0.03,
                     bold=True, origin=(-0.5, 0))
        if M.text_width(nm) > w - 0.024:
            nm.scale = 0.8 * (w - 0.024) / M.text_width(nm)
        tags = []
        if m.get("points"):
            tags.append(f"Точек: {m['points']}")
        tags.append({"sunset": "закат", "day": "день", "night": "ночь", "overcast": "пасмурно",
                     "fog": "туман"}.get(m.get("time", "day"), ""))
        M.label(" · ".join(t for t in tags if t), root, (-w / 2 + 0.012, -h / 2 + 0.024), 0.56, UI["text_dim"], z=-0.03,
                origin=(-0.5, 0))
        # галочка
        bx, by = w / 2 - 0.022, h / 2 - 0.022
        M.ui_rect(root, (bx, by), (0.03, 0.03), "#0b1222", 0.9, 0.006, z=-0.03)
        if on:
            M.ui_rect(root, (bx, by), (0.024, 0.024), UI["cyan"], 1.0, 0.005, z=-0.035)
            M.label("✓" if M._supported("✓") else "+", root, (bx, by), 0.9, "#0b1222", origin=(0, 0), z=-0.04, bold=True)
        if locked:
            M.ui_rect(root, (0, 0.02), (w * 0.8, 0.05), "#000000", 0.6, 0.01, z=-0.04)
            M.label("HYPER BIRD", root, (0, 0.02), 0.75, D.HYPER["color"], origin=(0, 0), z=-0.05, bold=True)
        self.cards[mp] = btn

    # ── действия ─────────────────────────────────────────────────────────
    def _set_cat(self, c):
        if self.busy() or c == self.cat:
            return
        self.cat = c
        modes = D.CATEGORY_BY_ID[c]["modes"]
        last = self.game.save.last.get("mode")
        self.mode = last if last in modes else modes[0]
        self.game.save.set_last(cat=c, mode=self.mode)
        self._build()

    def _set_mode(self, m):
        if self.busy():
            return
        self.mode = m
        self.game.save.set_last(cat=self.cat, mode=m)
        self._build()

    def _set_diff(self, d):
        self.diff = d
        self.game.save.set_last(difficulty=d)
        self._build()

    def _toggle_map(self, mp):
        if self.busy():
            return
        if self._locked():
            self.game.toast("Соревновательные режимы — только со статусом Hyper Bird", D.HYPER["color"])
            return
        self.game.save.toggle_map(self.mode, mp)
        self._build()

    def _all_maps(self):
        if not self.busy():
            self.game.save.set_maps(self.mode, self._maps())
            self._build()

    def _clear_maps(self):
        if not self.busy():
            self.game.save.set_maps(self.mode, [])
            self._build()

    def _buy_hyper(self):
        g = self.game
        s = g.save
        price = D.HYPER["price"]
        if s.feathers < price:
            g.toast(f"Нужно {D.fmt_int(price)} перьев", UI["red"])
            g.audio.play("error", 0.6)
            return

        def buy():
            if s.buy_hyper():
                g.audio.play("buy", 0.9)
                g.toast(f"{D.HYPER['name']} активен ещё {D.fmt_hms(s.hyper_left())}", D.HYPER["color"])
                self._build()

        ext = s.hyper_active()
        g.modal("Продлить Hyper Bird?" if ext else "Купить Hyper Bird?",
                f"{'+1 час' if ext else '1 час'} статуса за {D.fmt_int(price)} перьев. Открывает соревновательные "
                f"режимы, звания и Эло, +10% перьев за бои.", on_yes=buy, yes="КУПИТЬ")

    def _tick_hyper(self):
        if self.hyper_lbl is None:
            return
        s = self.game.save
        if s.hyper_active():
            M.set_text(self.hyper_lbl, f"осталось {D.fmt_hms(s.hyper_left())}")
            self.hyper_lbl.color = M.col(UI["green"])
        else:
            M.set_text(self.hyper_lbl, "не активен")
            self.hyper_lbl.color = M.col(UI["red"])

    def _go(self):
        """Без фейкового поиска: сразу в бой на случайной из отмеченных карт."""
        if self._launching or self._locked() or not self._selected():
            return
        self._launching = True
        g = self.game
        mp = random.choice(self._selected())
        diff = g.save.ranked_difficulty(self.mode) or self.diff
        g.save.set_last(cat=self.cat, mode=self.mode, map_id=mp,
                        difficulty=self.diff if not D.MODES[self.mode].get("ranked") else None)
        g.audio.play("whoosh", 0.6)
        g.start_battle(self.mode, mp, diff)

    def _back(self):
        self.game.goto("menu")

    # ── кадр ─────────────────────────────────────────────────────────────
    def update(self, dt):
        self._tick_t += dt
        if self._tick_t >= 1.0:
            self._tick_t = 0.0
            self._tick_hyper()

    def input(self, key):
        if key == "escape":
            self._back()
        elif key == "enter":
            self._go()

    def destroy(self):
        destroy(self.root)


# ═══════════════════════════════════════════════════════════════════════════
#  ИТОГИ БОЯ
# ═══════════════════════════════════════════════════════════════════════════

class ResultsScreen:
    def __init__(self, game, result, before=None):
        self.game = game
        self.r = result
        s = game.save
        self.root = Entity(parent=camera.ui)
        game.stage.activate(orbit=False, offset=0.34)
        bid = result["bird"]
        st = s.bird(bid)
        game.stage.set_bird(bid, st["skin"], st["evolved"])
        game.audio.play_music("menu")
        a = ar()
        Entity(parent=self.root, model=M.gradient_mesh(a * 0.7, 1.0, (0.027, 0.035, 0.07, 0.95), (0.027, 0.035, 0.07, 0.0)),
               x=-a / 2 + a * 0.35, z=0.05)
        won = result["won"]
        x0 = -a / 2 + 0.06
        draw = result.get("title", "").upper().startswith("НИЧЬЯ")
        M.label(result["title"], self.root, (x0, 0.42), 3.0, UI["amber"] if draw else (UI["green"] if won else UI["red"]),
                bold=True)
        M.label(result["sub"], self.root, (x0, 0.33), 1.0, UI["text_dim"])
        md = D.MODES[result["mode"]]
        diff = D.DIFFICULTIES[result["difficulty"]]["name"]
        tag = D.CATEGORY_BY_ID[md["cat"]]["name"].capitalize()
        M.label(f"{tag} · {md['name']} · {D.MAPS[result['map']]['name']} · {diff}", self.root, (x0, 0.29), 0.8,
                UI["text_mute"])
        # статистика
        stats = []
        if result.get("rounds_for") is not None:
            stats.append(("Счёт", f"{result['rounds_for']} : {result['rounds_against']}"))
        elif result.get("capture") is not None:
            ca, cb = result["capture"]
            stats.append(("Удержание", f"{int(round(ca * 100))}% : {int(round(cb * 100))}%"))
        elif D.mode_base(result["mode"]) in ("br", "carpet"):
            stats.append(("Место", f"#{result['place']} / {result['total']}"))
        if D.mode_base(result["mode"]) == "waves":
            stats.append(("Волн отбито", str(result["wave"])))
        stats += [("Сбито", str(result["kills"])), ("Урон", D.fmt_int(result["damage"])),
                  ("Время", D.fmt_time(result["duration"]))]
        for i, (n, v) in enumerate(stats[:5]):
            x = x0 + 0.005 + i * 0.17
            M.label(v, self.root, (x, 0.22), 1.35, UI["text"], bold=True)
            M.label(n, self.root, (x, 0.17), 0.72, UI["text_dim"])
        # раунды по порядку
        log = result.get("round_log") or []
        if log:
            for i, w in enumerate(log[:12]):
                c = UI["green"] if w == "A" else UI["red"]
                M.ui_rect(self.root, (x0 + 0.01 + i * 0.026, 0.135), (0.02, 0.012), c, 0.95, 0.004)
        # награды
        rw = result["rewards"]
        P = M.Panel(self.root, (x0 + 0.3, -0.03), (0.6, 0.27), alpha=0.88)
        M.label("НАГРАДЫ", P, (-0.28, 0.11), 0.85, UI["amber"], bold=True)
        y = 0.075
        for name, val in rw["breakdown"][:6]:
            M.label(name, P, (-0.28, y), 0.7, UI["text_dim"])
            M.label(f"+{val}" if isinstance(val, (int, float)) else str(val), P, (0.0, y), 0.7, UI["text"],
                    origin=(0.5, 0.5))
            y -= 0.027
        for i, (n, v, c) in enumerate((("Перья", rw["feathers"], UI["amber"]), ("Опыт птицы", rw["xp"], UI["xp"]),
                                       ("SP", rw["sp"], UI["violet"]))):
            M.label(f"+{D.fmt_int(v)}", P, (0.27, 0.07 - i * 0.065), 1.35, c, origin=(0.5, 0.5), bold=True)
            M.label(n, P, (0.27, 0.037 - i * 0.065), 0.62, UI["text_dim"], origin=(0.5, 0.5))
        # звание / Эло
        if result.get("rank_after") is not None:
            R = M.Panel(self.root, (x0 + 0.3, -0.215), (0.6, 0.085), alpha=0.9, border=D.HYPER["color"])
            if md.get("ranked") == "elo":
                name, c, sub = D.elo_info(result["rank_after"])
                dlt = int(result.get("elo_delta", 0))
                M.label("РЕЙТИНГ ПРЕМЬЕРА", R, (-0.28, 0.025), 0.62, UI["text_mute"], bold=True)
                M.label(name, R, (-0.28, -0.012), 1.3, c, bold=True, origin=(-0.5, 0))
                if result["rank_after"].get("played", 0) >= D.ELO_CALIBRATION:
                    M.label(f"{'+' if dlt >= 0 else ''}{dlt}", R, (0.27, 0.0), 1.4, UI["green"] if dlt >= 0 else UI["red"],
                            origin=(0.5, 0), bold=True)
                else:
                    M.label(sub, R, (0.27, 0.0), 0.75, UI["text_dim"], origin=(0.5, 0))
            else:
                b0, b1 = result.get("rank_before", {}), result["rank_after"]
                name, c, sub = D.rank_info(b1)
                M.label(f"ЗВАНИЕ · {md['short'].upper()}", R, (-0.28, 0.025), 0.62, UI["text_mute"], bold=True)
                M.label(name, R, (-0.28, -0.012), 1.2, c, bold=True, origin=(-0.5, 0))
                if b1.get("played", 0) > D.RANK_CALIBRATION and b0.get("played", 0) >= D.RANK_CALIBRATION:
                    if b1["rank"] > b0.get("rank", 0):
                        txt, tc = "ПОВЫШЕНИЕ!", UI["green"]
                    elif b1["rank"] < b0.get("rank", 0):
                        txt, tc = "ПОНИЖЕНИЕ", UI["red"]
                    else:
                        dv = int(b1.get("rp", 0) - b0.get("rp", 0))
                        txt, tc = f"{'+' if dv >= 0 else ''}{dv} очков", UI["green"] if dv >= 0 else UI["red"]
                    M.label(txt, R, (0.27, 0.012), 0.95, tc, origin=(0.5, 0), bold=True)
                    M.label(sub, R, (0.27, -0.02), 0.6, UI["text_dim"], origin=(0.5, 0))
                else:
                    M.label(sub, R, (0.27, 0.0), 0.75, UI["text_dim"], origin=(0.5, 0))
            yb = -0.29
        else:
            yb = -0.2
        # прогресс птицы
        cap = D.level_cap(st["stars"])
        M.label(f"{D.bird_display_name(bid, st['evolved'])}: ур. {st['level']} / {cap}", self.root, (x0, yb), 0.9,
                UI["text"], bold=True)
        if st["level"] < cap:
            cost = D.level_cost(st["level"])
            self.xp_bar = M.Bar(self.root, (x0 + 0.3, yb - 0.035), (0.6, 0.014), UI["xp"], value=0)
            self.xp_target = D.clamp(st["xp"] / cost, 0, 1)
            M.label(f"{int(st['xp'])} / {cost}", self.root, (x0 + 0.6, yb), 0.7, UI["text_dim"], origin=(0.5, 0.5))
        else:
            self.xp_bar = None
            M.label(D.MAX_LEVEL_TEXT if st["level"] >= D.MAX_LEVEL else "Кап уровня — нужна новая звезда", self.root,
                    (x0 + 0.6, yb), 0.7, UI["amber"], origin=(0.5, 0.5))
        # советы
        hints = list(result.get("hints", []))
        hints.insert(0, s.next_hint(bid))
        y = yb - 0.07
        for h in [h for h in hints if h][:1 if result.get("rank_after") is not None else 3]:
            M.label("· " + M.T(h), self.root, (x0, y), 0.7, UI["cyan"])
            y -= 0.028
        # кнопки
        M.Btn("ЕЩЁ РАЗ", self.root, (x0 + 0.1, -0.44), (0.19, 0.06), color="#0b3b4a", accent=UI["cyan"], bold=True,
              on_click=lambda: game.play_again(result))
        M.Btn("К РЕЖИМАМ", self.root, (x0 + 0.3, -0.44), (0.19, 0.06), on_click=lambda: game.goto("play"))
        ready = s.upgrade_ready(bid)
        M.Btn("ПРОКАЧКА" + (" (!)" if ready else ""), self.root, (x0 + 0.5, -0.44), (0.19, 0.06), accent=UI["amber"],
              on_click=lambda: game.goto("hangar", open_upgrade=True))
        self.t = 0.0
        game.audio.play("coin", 0.8)

    def get_state(self):
        return {"t": self.t}

    def set_state(self, st):
        self.t = max(self.t, st.get("t", 0.0))

    def update(self, dt):
        self.t += dt
        if self.xp_bar is not None:
            self.xp_bar.set(self.xp_target * smooth(self.t / 1.2))

    def input(self, key):
        if key == "escape":
            self.game.goto("menu")
        elif key == "enter":
            self.game.play_again(self.r)

    def destroy(self):
        destroy(self.root)


# ═══════════════════════════════════════════════════════════════════════════
#  НАСТРОЙКИ (вкладки: игра, графика, экран, звук)
# ═══════════════════════════════════════════════════════════════════════════

class SettingsScreen:
    TABS = (("game", "ИГРА"), ("gfx", "ГРАФИКА"), ("screen", "ЭКРАН"), ("audio", "ЗВУК"))

    def __init__(self, game, tab="game"):
        self.game = game
        self.root = Entity(parent=camera.ui)
        game.stage.activate(orbit=False, offset=0.0)
        fullscreen_rect(self.root, UI["bg"], 0.8, z=0.1)
        self.top = TopBar(game, self.root, "НАСТРОЙКИ", back=lambda: game.goto("menu"))
        self.tab = tab if tab in dict(self.TABS) else "game"
        self.ui = Entity(parent=self.root)
        self.restart_note = False
        self._build()

    def get_state(self):
        return {"tab": self.tab}

    def set_state(self, st):
        self.tab = st.get("tab", "game")
        self._build()

    def _set_tab(self, k):
        self.tab = k
        self._build()

    def _build(self):
        destroy(self.ui)
        self.ui = Entity(parent=self.root)
        a = ar()
        x0 = -a / 2 + 0.03
        cx = x0
        for k, n in self.TABS:
            sel = k == self.tab
            lbl = M.label(n, self.ui, (cx, 0.385), 1.1, UI["text"] if sel else UI["text_mute"], origin=(-0.5, 0),
                          bold=True, z=-0.03)
            w = M.text_width(lbl)
            b = M.Btn("", self.ui, (cx + w / 2, 0.385), (w + 0.02, 0.05), border=False,
                      on_click=lambda k=k: self._set_tab(k), z=-0.01)
            b.color = M.col(UI["bg"], 0.0)
            b.highlight_color = M.col("#ffffff", 0.05)
            b.pressed_color = M.col("#ffffff", 0.08)
            if sel:
                M.ui_rect(self.ui, (cx + w / 2, 0.357), (w, 0.004), UI["cyan"], 1.0, z=-0.03)
            cx += w + 0.05
        M.ui_rect(self.ui, (0, 0.352), (a, 0.0015), UI["border"], 0.7, z=-0.02)
        getattr(self, "_tab_" + self.tab)()

    # ── общие строки ─────────────────────────────────────────────────────
    def _toggle_row(self, parent, x, y, w, key, name, note=""):
        on = bool(self.game.save.settings.get(key))
        b = M.Btn(f"{name}: {'ВКЛ' if on else 'ВЫКЛ'}", parent, (x + w / 2, y), (w, 0.044), text_scale=0.7,
                  on_click=lambda: self._toggle(key), border=UI["green"] if on else UI["border"])
        if note:
            M.label(note, parent, (x + w + 0.012, y), 0.56, UI["text_mute"], origin=(-0.5, 0))
        return b

    def _toggle(self, key):
        v = not bool(self.game.save.settings.get(key))
        self.game.set_setting(key, v)
        if key in ("gfx_vsync", "gfx_msaa"):
            self.restart_note = True
        self._build()

    def _set(self, key, v, rebuild=False):
        self.game.set_setting(key, v)
        if rebuild:
            self._build()

    # ── вкладки ──────────────────────────────────────────────────────────
    def _tab_game(self):
        g = self.game
        st = g.save.settings
        a = ar()
        P = M.Panel(self.ui, (-a / 2 + 0.36, -0.03), (0.66, 0.7), alpha=0.9)
        P.bg.collider = "box"
        M.label("УПРАВЛЕНИЕ", P, (-0.3, 0.31), 0.95, UI["cyan"], bold=True)
        M.UISlider("Чувствительность мыши", P, (-0.28, 0.24), 0.56, st["sensitivity"], 0.2, 3.0,
                   on_change=lambda v: g.set_setting("sensitivity", v), fmt=lambda v: f"{v:.2f}")
        M.UISlider("Тряска камеры", P, (-0.28, 0.165), 0.56, st["camera_shake"], 0, 1,
                   on_change=lambda v: g.set_setting("camera_shake", v))
        M.label("ИНТЕРФЕЙС", P, (-0.3, 0.085), 0.95, UI["cyan"], bold=True)
        for i, (key, name) in enumerate((("invert_y", "Инверсия мыши Y"), ("show_fps", "Счётчик FPS"),
                                         ("hitboxes", "Показывать хитбоксы"))):
            self._toggle_row(P, -0.3, 0.03 - i * 0.055, 0.34, key, name)
        Z = M.Panel(P, (0, -0.26), (0.6, 0.13), alpha=0.9, border=UI["red"])
        M.label("Опасная зона", Z, (-0.28, 0.04), 0.85, UI["red"], bold=True)
        M.label("Удалить весь прогресс: птиц, перья, предметы и статистику.", Z, (-0.28, 0.008), 0.6,
                UI["text_dim"])
        M.Btn("СБРОСИТЬ ПРОГРЕСС", Z, (0.15, -0.035), (0.26, 0.042), color="#2a0f1a", accent=UI["red"],
              text_scale=0.75, on_click=self._reset)
        if g.admin_revealed:
            M.Btn("Служебный доступ", P, (-0.13, -0.15), (0.34, 0.044), text_scale=0.7, color="#1a0f24",
                  accent=UI["magenta"], border=UI["magenta"], on_click=g.ask_admin)
            M.label("для разработчиков · нужен пароль", P, (0.05, -0.15), 0.56, UI["text_mute"], origin=(-0.5, 0))
        R = M.Panel(self.ui, (a / 2 - 0.36, -0.03), (0.66, 0.7), alpha=0.9)
        M.label("КЛАВИШИ", R, (-0.3, 0.31), 0.95, UI["cyan"], bold=True)
        for i, (k, v) in enumerate(D.CONTROLS):
            yy = 0.25 - i * 0.042
            M.Chip(k, R, (-0.3, yy), UI["panel_hi"], UI["text"], h=0.03, scale=0.62, bold=True)
            M.label(v, R, (-0.14, yy), 0.66, UI["text_dim"], origin=(-0.5, 0))
        # номер сборки: 5 кликов — открывает секретный пункт (как «режим разработчика»)
        bl = M.label(f"Сборка {D.VERSION_FULL} · {D.BUILD_ID}", R, (-0.3, -0.31), 0.6, UI["text_mute"],
                     origin=(-0.5, 0))
        bw = M.text_width(bl)
        hb = M.Btn("", R, (-0.3 + bw / 2, -0.31), (bw + 0.02, 0.032), border=False, sound=None,
                   on_click=self._build_click, z=-0.005)
        hb.color = M.col(UI["bg"], 0.0)
        hb.highlight_color = M.col("#ffffff", 0.02)
        hb.pressed_color = M.col("#ffffff", 0.04)

    def _build_click(self):
        g = self.game
        if g.admin_revealed:
            g.toast("Служебный доступ уже открыт", UI["magenta"])
            return
        now = time.time()
        if now - getattr(self, "_bc_t", 0.0) > 2.5:
            self._bc_n = 0
        self._bc_t = now
        self._bc_n = getattr(self, "_bc_n", 0) + 1
        left = D.ADMIN_SECRET_CLICKS - self._bc_n
        if left <= 0:
            g.admin_revealed = True
            g.audio.play("zap", 0.6)
            g.toast("Открыт пункт «Служебный доступ»", UI["magenta"])
            self._build()
        elif left <= 2:
            g.toast(f"Ещё {left}…", UI["text_dim"])

    def _tab_gfx(self):
        g = self.game
        st = g.save.settings
        a = ar()
        P = M.Panel(self.ui, (0, -0.055), (min(a - 0.06, 1.5), 0.77), alpha=0.9)
        P.bg.collider = "box"
        pw = P.w
        lx = -pw / 2 + 0.03
        M.label("ПРЕДУСТАНОВКА", P, (lx, 0.295), 0.9, UI["cyan"], bold=True, origin=(-0.5, 0))
        opts = [(k, D.QUALITY_PRESETS[k]["name"]) for k in D.QUALITY_ORDER]
        cur = st.get("quality", "medium")
        seg = M.Segmented(opts, P, (lx + 0.27, 0.295), 0.5, 0.046, cur if cur in D.QUALITY_PRESETS else None,
                          lambda v: self._set("quality", v, True), text_scale=0.82)
        if cur not in D.QUALITY_PRESETS:
            for b in seg.buttons:
                b.set_color(UI["panel_hi"])
                b.set_border(UI["border"], 0.7)
            M.Chip(D.QUALITY_NAMES["custom"], P, (lx + 0.785, 0.295), UI["amber"], "#0b1222", h=0.034, scale=0.7)
        M.label("Предустановка задаёт все параметры ниже; любое ручное изменение — «Своя».", P,
                (lx, 0.262), 0.6, UI["text_mute"])
        # слайдеры — две колонки
        sliders = [k for k in D.GFX_ORDER if D.GFX_LIMITS[k][3] not in ("bool", "choice")]
        toggles = [k for k in D.GFX_ORDER if D.GFX_LIMITS[k][3] == "bool"]
        when_txt = {"live": "", "battle": " · со след. боя", "restart": " · после перезапуска"}
        colw = (pw - 0.09) / 2
        for i, k in enumerate(sliders):
            lo, hi, name, fmt, when = D.GFX_LIMITS[k]
            col_, row = i % 2, i // 2
            x = lx + col_ * (colw + 0.03)
            y = 0.19 - row * 0.075
            if fmt == "%":
                f = (lambda v: f"{int(round(v * 100))}%")
            elif fmt == "x":
                f = (lambda v: f"x{v:.2f}")
            else:
                f = (lambda v, u=fmt: f"{int(round(v))} {u}")
            M.UISlider(name + when_txt[when], P, (x, y), colw - 0.02, float(st.get(k, lo)), lo, hi,
                       on_change=lambda v, k=k: self._gfx_changed(k, v), fmt=f)
        y = 0.19 - ((len(sliders) + 1) // 2) * 0.075 + 0.02
        M.label("ЭФФЕКТЫ", P, (lx, y), 0.85, UI["cyan"], bold=True)
        y -= 0.045
        tw = (pw - 0.09) / 2
        for i, k in enumerate(toggles):
            name, when = D.GFX_LIMITS[k][2], D.GFX_LIMITS[k][4]
            col_, row = i % 2, i // 2
            self._toggle_row(P, lx + col_ * (tw + 0.03), y - row * 0.052, tw * 0.72, k, name,
                             when_txt[when].strip(" ·"))
        y -= ((len(toggles) + 1) // 2) * 0.052 + 0.01
        M.label("СГЛАЖИВАНИЕ И КАДРЫ", P, (lx, y), 0.85, UI["cyan"], bold=True)
        y -= 0.05
        M.label("MSAA", P, (lx, y), 0.7, UI["text_dim"], origin=(-0.5, 0))
        M.Segmented([(v, n) for v, n in D.MSAA_OPTIONS], P, (lx + 0.08, y), 0.32, 0.04, int(st.get("gfx_msaa", 0)),
                    lambda v: self._restart_set("gfx_msaa", v), text_scale=0.7)
        M.label("Лимит FPS", P, (lx + 0.45, y), 0.7, UI["text_dim"], origin=(-0.5, 0))
        M.Segmented([(v, n) for v, n in D.FPS_LIMIT_OPTIONS], P, (lx + 0.57, y), 0.42, 0.04,
                    int(st.get("gfx_fps_limit", 0)), lambda v: self._set("gfx_fps_limit", v), text_scale=0.7)
        self._toggle_row(P, lx + 1.03 if pw > 1.3 else lx, y if pw > 1.3 else y - 0.052, 0.22, "gfx_vsync",
                         "V-Sync")
        M.label("MSAA и V-Sync применяются после перезапуска игры. Масштаб рендера < 100% сильно "
                "разгружает слабые видеокарты.", P, (lx, -0.36 if pw > 1.3 else -0.405), 0.6,
                UI["amber"] if self.restart_note else UI["text_mute"])

    def _gfx_changed(self, k, v):
        before = self.game.save.settings.get("quality")
        self.game.set_setting(k, v)
        if self.game.save.settings.get("quality") != before:
            self._build_later = True

    def _restart_set(self, k, v):
        self.restart_note = True
        self._set(k, v, True)

    def _tab_screen(self):
        g = self.game
        st = g.save.settings
        P = M.Panel(self.ui, (0, 0.0), (0.9, 0.5), alpha=0.9)
        lx = -0.42
        M.label("РЕЖИМ ОКНА", P, (lx, 0.21), 0.95, UI["cyan"], bold=True)
        M.Segmented(list(D.WINDOW_MODE_OPTIONS), P, (lx, 0.15), 0.84, 0.055, st.get("window_mode", "windowed"),
                    lambda v: self._set("window_mode", v, True), text_scale=0.85)
        import display as DSP
        w, h = DSP.current_size()
        mw, mh = DSP.monitor_rect()[2:4]
        M.label(f"Сейчас: {w}×{h} · монитор {mw}×{mh}", P, (lx, 0.095), 0.7, UI["text_dim"])
        notes = [
            "Оконный — окно можно тянуть за край, интерфейс перестроится сам.",
            "Без рамки — окно во весь экран без смены видеорежима: быстрое Alt+Tab.",
            "Полный экран — эксклюзивный режим монитора.",
            "Режим и размер окна сохраняются и больше не сбрасываются при смене экранов.",
        ]
        for i, n in enumerate(notes):
            M.label("· " + n, P, (lx, 0.04 - i * 0.035), 0.62, UI["text_mute"])
        M.Btn("Окно по умолчанию (1280×720)", P, (lx + 0.17, -0.19), (0.34, 0.045), text_scale=0.7,
              on_click=self._default_window)

    def _default_window(self):
        g = self.game
        g.save.settings["window_size"] = [1280, 720]
        g.set_setting("window_mode", "windowed")
        g._last_size = (1280, 720)
        self._build()

    def _tab_audio(self):
        g = self.game
        st = g.save.settings
        P = M.Panel(self.ui, (0, 0.03), (0.7, 0.4), alpha=0.9)
        P.bg.collider = "box"
        M.label("ГРОМКОСТЬ", P, (-0.32, 0.16), 0.95, UI["cyan"], bold=True)
        for i, (name, key) in enumerate((("Общая громкость", "master"), ("Музыка", "music"), ("Звуки", "sfx"))):
            M.UISlider(name, P, (-0.3, 0.09 - i * 0.08), 0.6, st[key], 0, 1,
                       on_change=lambda v, k=key: g.set_setting(k, v))

    def _reset(self):
        def step2():
            self.game.modal("Точно-точно?", "Это последнее предупреждение. Сохранение будет стёрто без возврата.",
                            on_yes=self.game.reset_progress, yes="СТЕРЕТЬ", danger=True)
        self.game.modal("Сбросить прогресс?", "Все птицы, перья, предметы и статистика будут удалены. "
                                              "Настройки останутся.", on_yes=step2, yes="СБРОСИТЬ", danger=True)

    def update(self, dt):
        if getattr(self, "_build_later", False) and not mouse.left:
            self._build_later = False
            self._build()

    def input(self, key):
        if key == "escape":
            self.game.goto("menu")

    def destroy(self):
        destroy(self.root)


# ═══════════════════════════════════════════════════════════════════════════
#  АДМИН-ПАНЕЛЬ
# ═══════════════════════════════════════════════════════════════════════════

class AdminPanel:
    def __init__(self, game):
        self.game = game
        self.root = Entity(parent=camera.ui, z=-0.7)
        fullscreen_rect(self.root, "#000000", 0.6, z=0.02, collider=True)
        P = M.Panel(self.root, (0, 0), (0.72, 0.6), alpha=0.97, border=UI["magenta"])
        M.label("АДМИН-ПАНЕЛЬ", P, (0, 0.28), 1.5, UI["magenta"], origin=(0, 0.5), bold=True)
        M.label("Служебный доступ. Для тестов и баловства.", P, (0, 0.22), 0.75, UI["text_dim"], origin=(0, 0.5))
        s = game.save
        cur = s.selected
        acts = [
            ("+10 000 перьев", lambda: s.admin_feathers(10000)),
            ("+5 000 SP", lambda: s.admin_sp(5000)),
            ("+1 все перья-предметы", lambda: s.admin_all_feather_items(1)),
            ("+1 Мутаген", lambda: s.admin_item("mutagen", 1)),
            ("Открыть всех птиц", s.admin_all_birds),
            ("Макс. текущая птица", lambda: s.admin_max_bird(s.selected)),
            ("+1 000 опыта птице", lambda: s.admin_xp(s.selected, 1000)),
            ("Сбросить гарант", s.admin_reset_pity),
            ("Hyper Bird +1 ч", self._hyper),
            ("Звания: калибровка", self._calib),
        ]
        for i, (name, fn) in enumerate(acts):
            x = -0.17 + (i % 2) * 0.34
            y = 0.12 - (i // 2) * 0.062
            M.Btn(name, P, (x, y), (0.32, 0.06), text_scale=0.8, accent=UI["magenta"],
                  on_click=lambda fn=fn, name=name: self._do(fn, name))
        M.Btn("ЗАКРЫТЬ", P, (0, -0.25), (0.3, 0.055), on_click=game.close_admin, bold=True)

    def _hyper(self):
        s = self.game.save
        import time as _t
        s.data["hyper_until"] = max(s.data.get("hyper_until", 0.0), _t.time()) + D.HYPER["duration"]
        s.mark()
        return f"{D.HYPER['name']}: осталось {D.fmt_hms(s.hyper_left())}"

    def _calib(self):
        s = self.game.save
        for m in ("comp", "wingman", "duel"):
            st = s.rank_state(m)
            if st.get("played", 0) < D.RANK_CALIBRATION:
                st.update({"played": D.RANK_CALIBRATION, "wins": 2, "rank": 6, "rp": 30})
        pr = s.rank_state("premier")
        if pr.get("played", 0) < D.ELO_CALIBRATION:
            pr.update({"played": D.ELO_CALIBRATION, "wins": 2, "elo": 1200, "best": 1200})
        s.mark()
        return "Калибровка званий и Эло пропущена"

    def _do(self, fn, name):
        res = fn()
        self.game.save.save()
        msg = name
        if isinstance(res, tuple) and len(res) >= 2 and isinstance(res[1], str):
            msg = res[1]
        elif isinstance(res, str):
            msg = res
        self.game.toast(msg, UI["magenta"])
        self.game.audio.play("buy", 0.7)
        self.game.refresh_screen()

    def destroy(self):
        destroy(self.root)
