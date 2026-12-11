# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.10 — world.py
Карты: рельеф (карта высот), декор, коллизии (AABB/цилиндры + провода со
spatial hash), ломающиеся объекты, пикапы, небо, вода, атмосферные частицы,
точки появления (в т.ч. базы команд), точки «Хот-Спота», картинка миникарты.
Карты «Хот-Спота»: Водокачка (1 точка), Переправа (2), Теплотрасса (3).
"""

import math
import random

import numpy as np
from ursina import Entity, Vec3, Color, destroy, scene, camera

import data as D
import models as M

CELL = 16.0


# ═══════════════════════════════════════════════════════════════════════════
#  ШУМ
# ═══════════════════════════════════════════════════════════════════════════

def value_noise(N, cells, rng):
    g = max(2, int(cells))
    grid = rng.uniform(-1.0, 1.0, (g + 2, g + 2))
    xs = np.linspace(0, g, N + 1)
    i = np.clip(np.floor(xs).astype(int), 0, g)
    f = xs - i
    f = f * f * (3 - 2 * f)
    a = grid[np.ix_(i, i)]
    b = grid[np.ix_(i + 1, i)]
    c = grid[np.ix_(i, i + 1)]
    d = grid[np.ix_(i + 1, i + 1)]
    fx = f[:, None]
    fz = f[None, :]
    return (a * (1 - fx) + b * fx) * (1 - fz) + (c * (1 - fx) + d * fx) * fz


def fbm(N, cells, octaves, rng):
    out = np.zeros((N + 1, N + 1))
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        out += value_noise(N, cells * (2 ** o), rng) * amp
        tot += amp
        amp *= 0.5
    return out / tot


# ═══════════════════════════════════════════════════════════════════════════
#  ЛОМАЮЩИЕСЯ ОБЪЕКТЫ И ПИКАПЫ
# ═══════════════════════════════════════════════════════════════════════════

class Breakable:
    def __init__(self, world, kind, x, y, z, yaw=0.0, respawn=True):
        self.world = world
        self.kind = kind
        self.cfg = D.BREAKABLES[kind]
        self.pos = Vec3(x, y, z)
        self.max_hp = self.cfg["hp"]
        self.hp = self.max_hp
        self.alive = True
        self.respawn = respawn
        self.respawn_t = 0.0
        self.punch = 0.0
        sx, sy, sz = self.cfg["size"]
        self.size = (sx, sy, sz)
        self.e = M.make_breakable_model(kind, parent=world.root)
        self.e.position = self.pos
        self.e.rotation_y = yaw
        self.radius = max(sx, sz) * 0.6

    def box(self):
        sx, sy, sz = self.size
        x, y, z = self.pos
        return (x - sx / 2, y, z - sz / 2, x + sx / 2, y + sy, z + sz / 2)

    def center(self):
        return self.pos + Vec3(0, self.size[1] * 0.5, 0)

    def hit(self, dmg):
        """Возвращает True, если объект сломан этим ударом."""
        if not self.alive:
            return False
        self.hp -= dmg
        self.punch = 0.18
        if self.hp <= 0:
            self.alive = False
            self.e.enabled = False
            self.respawn_t = D.BREAKABLE_RESPAWN
            return True
        return False

    def update(self, dt):
        if not self.alive:
            if self.respawn:
                self.respawn_t -= dt
                if self.respawn_t <= 0:
                    self.alive = True
                    self.hp = self.max_hp
                    self.e.enabled = True
                    self.e.scale = 0.01
                    self.punch = -0.4
            return
        if self.punch > 0:
            self.punch = max(0.0, self.punch - dt)
            k = self.punch / 0.18
            self.e.scale = (1 + 0.12 * k, 1 - 0.1 * k, 1 + 0.12 * k)
        elif self.punch < 0:
            self.punch = min(0.0, self.punch + dt)
            self.e.scale = 1.0 + self.punch * 2.4 if self.punch < -0.01 else 1.0
            if self.punch >= 0:
                self.e.scale = 1.0


class Pickup:
    far = False

    def __init__(self, world, kind, x, y, z, respawn=True, life=None):
        self.world = world
        self.kind = kind
        self.cfg = D.PICKUPS[kind]
        self.base = Vec3(x, y, z)
        self.pos = Vec3(x, y + 1.1, z)
        self.alive = True
        self.respawn = respawn
        self.respawn_t = 0.0
        self.life = life
        self.t = random.uniform(0, 6)
        self.e = M.make_pickup_model(kind, parent=world.root)
        self.e.position = self.pos
        self.ring = M.E(M.shared_mesh("ring_thin"), parent=world.root, pos=(x, y + 0.08, z),
                        scale=(0.9, 1, 0.9), color=self.cfg["color"], emissive=1.0, alpha=0.7)

    def collect(self):
        if not self.alive:
            return False
        self.alive = False
        self.e.enabled = False
        self.ring.enabled = False
        self.respawn_t = D.PICKUP_RESPAWN
        if not self.respawn:
            self.life = 0.0
        return True

    def remove(self):
        destroy(self.e)
        destroy(self.ring)

    def update(self, dt):
        self.t += dt
        if not self.alive:
            if self.respawn:
                self.respawn_t -= dt
                if self.respawn_t <= 0:
                    self.alive = True
                    self.e.enabled = True
                    self.ring.enabled = True
            return
        if self.life is not None:
            self.life -= dt
            if self.life <= 0:
                self.alive = False
                self.e.enabled = False
                self.ring.enabled = False
                return
            blink = self.life < 4 and int(self.life * 6) % 2 == 0
            self.e.visible = not blink and not self.far
        if self.far:
            return
        self.pos = self.base + Vec3(0, 1.1 + math.sin(self.t * 2.6) * 0.22, 0)
        self.e.position = self.pos
        self.e.rotation_y = self.t * 90
        s = 1.0 + math.sin(self.t * 5.0) * 0.06
        self.ring.scale = (0.9 * s, 1, 0.9 * s)


# ═══════════════════════════════════════════════════════════════════════════
#  МИР
# ═══════════════════════════════════════════════════════════════════════════

class World:
    def __init__(self, map_id, gfx=None, seed=None, effects=None, mode="br", progress=None):
        self.map_id = map_id
        self.m = D.MAPS[map_id]
        self.mode = mode
        if not isinstance(gfx, dict):
            gfx = D.graphics({"quality": gfx if gfx in D.QUALITY_PRESETS else "medium"})
        self.q = gfx
        self.decor_k = self.q["decor"]
        self.rng = random.Random(seed if seed is not None else random.randrange(1 << 30))
        self.nrng = np.random.default_rng(self.rng.randrange(1 << 30))
        self.effects = effects
        self.R = self.m["radius"]
        self.ceiling = self.m["ceiling"]
        self.root = Entity()
        self.colliders = []
        self.grid = {}
        self.wires = []
        self.wire_grid = {}
        self.roofs = []
        self.water = []          # (x, z, r, y)
        self.water_y = None
        self.breakables = []
        self.pickups = []
        self.free_spots = []
        self.zones = []
        self.statue = None
        self.extra_entities = []
        self.points = []
        self.custom_water = False
        self._anchors = {}
        self._cull_t = 0.0
        self._amb_t = 0.0
        self._progress = progress or (lambda f, s: None)

        # рельеф
        self.N = 96
        self.E = self.R * 1.45
        self.H = np.zeros((self.N + 1, self.N + 1))
        self.mb = M.MeshBuilder()       # статичный декор (освещается)
        self.glow = M.MeshBuilder()     # светящийся декор (окна, грибы, фонари)
        self._progress(0.05, "Рельеф")
        gen = getattr(self, "_gen_" + map_id)
        self._terrain_base()
        gen()
        self._progress(0.55, "Сборка мешей")
        self._build_terrain_mesh()
        self._flush_meshes()
        self._progress(0.75, "Небо и свет")
        self._build_sky()
        self._apply_light()
        self._progress(0.85, "Ящики и пикапы")
        pts_def = list(self.m["gen"].get("points", []))
        if not pts_def and self.mode == "hotspot":
            pts_def = self._fallback_points()
        for pt in pts_def:
            x, z = pt["pos"]
            self.points.append({"id": pt["id"], "name": pt["name"], "x": float(x), "z": float(z),
                                "r": float(pt["r"]),
                                "y": self.surface_y(x, z, below=max(self.floor_y(x, z), 0.0) + 3.0)})
        self._place_breakables()
        self._place_pickups()
        self._progress(1.0, "Готово")

    def _fallback_points(self):
        """Тренировка «Хот-Спот» на обычной карте: одна точка у центра, на открытом месте."""
        best = None
        for d in (0.0, 6.0, 12.0, 18.0, 26.0, 34.0):
            for k in range(8 if d > 0 else 1):
                a = k / 8 * math.tau
                x, z = math.cos(a) * d, math.sin(a) * d
                if self.is_open(x, z, 7.0):
                    best = (x, z)
                    break
            if best is not None:
                break
        if best is None:
            best = self.random_open(self.R * 0.35, r=6.0)
        return [{"id": "A", "name": "Центр", "pos": best, "r": 9.0}]

    # ── коллайдеры ────────────────────────────────────────────────────────
    def add_col(self, c):
        idx = len(self.colliders)
        self.colliders.append(c)
        if c[0] == "box":
            x0, z0, x1, z1 = c[1], c[3], c[4], c[6]
        else:
            x0, z0, x1, z1 = c[1] - c[3], c[2] - c[3], c[1] + c[3], c[2] + c[3]
        for gx in range(int(math.floor(x0 / CELL)), int(math.floor(x1 / CELL)) + 1):
            for gz in range(int(math.floor(z0 / CELL)), int(math.floor(z1 / CELL)) + 1):
                self.grid.setdefault((gx, gz), []).append(idx)
        return idx

    def add_cols(self, cols):
        for c in cols or []:
            self.add_col(c)

    def add_wire_segs(self, segs):
        for a, b in segs:
            idx = len(self.wires)
            self.wires.append((a, b))
            x0, x1 = min(a[0], b[0]) - 1, max(a[0], b[0]) + 1
            z0, z1 = min(a[2], b[2]) - 1, max(a[2], b[2]) + 1
            for gx in range(int(math.floor(x0 / CELL)), int(math.floor(x1 / CELL)) + 1):
                for gz in range(int(math.floor(z0 / CELL)), int(math.floor(z1 / CELL)) + 1):
                    self.wire_grid.setdefault((gx, gz), []).append(idx)

    def _near(self, x, z, r, grid):
        out = set()
        for gx in range(int(math.floor((x - r) / CELL)), int(math.floor((x + r) / CELL)) + 1):
            for gz in range(int(math.floor((z - r) / CELL)), int(math.floor((z + r) / CELL)) + 1):
                lst = grid.get((gx, gz))
                if lst:
                    out.update(lst)
        return out

    # ── высоты ────────────────────────────────────────────────────────────
    def ground_y(self, x, z):
        N, E = self.N, self.E
        u = (x + E) / (2 * E) * N
        v = (z + E) / (2 * E) * N
        if u < 0 or v < 0 or u >= N or v >= N:
            u = D.clamp(u, 0, N - 1e-3)
            v = D.clamp(v, 0, N - 1e-3)
        i, j = int(u), int(v)
        fu, fv = u - i, v - j
        H = self.H
        a = H[i, j] * (1 - fu) + H[i + 1, j] * fu
        b = H[i, j + 1] * (1 - fu) + H[i + 1, j + 1] * fu
        return float(a * (1 - fv) + b * fv)

    def floor_y(self, x, z):
        """Земля или вода — то, на чём можно стоять внизу."""
        g = self.ground_y(x, z)
        for wx, wz, wr, wy in self.water:
            if (x - wx) ** 2 + (z - wz) ** 2 < wr * wr and wy > g:
                return wy
        return g

    def in_water(self, x, z, y=None):
        for wx, wz, wr, wy in self.water:
            if (x - wx) ** 2 + (z - wz) ** 2 < wr * wr and wy > self.ground_y(x, z):
                if y is None or y <= wy + 0.3:
                    return True
        return False

    def surface_y(self, x, z, below=1e9):
        """Высота верхней поверхности в точке (земля, крыши), ниже below."""
        h = self.floor_y(x, z)
        for idx in self._near(x, z, 0.5, self.grid):
            c = self.colliders[idx]
            if c[0] == "box":
                if c[1] <= x <= c[4] and c[3] <= z <= c[6] and c[5] <= below:
                    h = max(h, c[5])
            else:
                if (x - c[1]) ** 2 + (z - c[2]) ** 2 <= c[3] ** 2 and c[5] <= below:
                    h = max(h, c[5])
        return h

    def point_blocked(self, x, y, z):
        if y < self.ground_y(x, z) - 0.05:
            return True
        for idx in self._near(x, z, 0.1, self.grid):
            c = self.colliders[idx]
            if c[0] == "box":
                if c[1] <= x <= c[4] and c[2] <= y <= c[5] and c[3] <= z <= c[6]:
                    return True
            else:
                if c[4] <= y <= c[5] and (x - c[1]) ** 2 + (z - c[2]) ** 2 <= c[3] ** 2:
                    return True
        return False

    def line_clear(self, a, b, step=1.2):
        a = Vec3(*a)
        b = Vec3(*b)
        d = b - a
        L = d.length()
        if L < 0.01:
            return True
        n = max(1, int(L / step))
        for i in range(1, n):
            p = a + d * (i / n)
            if self.point_blocked(p.x, p.y, p.z):
                return False
        return True

    def ray_hit(self, a, b, step=0.8):
        """Первая заблокированная точка на отрезке a→b (доля 0..1) или None."""
        a = Vec3(*a)
        b = Vec3(*b)
        d = b - a
        L = d.length()
        if L < 0.01:
            return None
        n = max(1, int(L / step))
        for i in range(1, n + 1):
            k = i / n
            p = a + d * k
            if self.point_blocked(p.x, p.y, p.z):
                return (i - 1) / n
        return None

    def sphere_free(self, x, y, z, r):
        """Сфера (центр x, y+r, z) ни во что не упирается."""
        cy = y + r
        if self.point_blocked(x, cy, z):
            return False
        for idx in self._near(x, z, r + 0.5, self.grid):
            if self._push(self.colliders[idx], x, cy, z, r * 0.9) is not None:
                return False
        return True

    def free_spot(self, x, y, z, r):
        """Ближайшая свободная точка (ноги) рядом с (x, y, z): кольца вокруг и
        крыша над препятствием. Если ничего — поднимаем на верх коллайдера."""
        if self.sphere_free(x, y, z, r):
            return x, y, z
        for rad in (0.6, 1.2, 1.9, 2.7, 3.6, 4.8, 6.2):
            n = 8 if rad < 2 else 12
            for i in range(n):
                a = i / n * math.tau
                px, pz = x + math.cos(a) * rad, z + math.sin(a) * rad
                py = max(y, self.floor_y(px, pz))
                if self.sphere_free(px, py, pz, r):
                    return px, py, pz
        top = self.surface_y(x, z, below=1e9)
        x, y2, z = self.clamp_bounds(x, top + 0.05, z)
        return x, y2, z

    # ── столкновение сферы ────────────────────────────────────────────────
    def collide(self, x, y, z, r, include_breakables=True):
        """
        Выталкивает сферу из коллайдеров. Возвращает (x, y, z, support_y|None, wall_normal|None).
        support_y — высота поверхности, на которую сфера опирается снизу.
        """
        support = None
        wall = None
        for _ in range(2):
            moved = False
            for idx in self._near(x, z, r + 0.5, self.grid):
                c = self.colliders[idx]
                res = self._push(c, x, y, z, r)
                if res is not None:
                    x, y, z, kind, val = res
                    moved = True
                    if kind == "up":
                        support = val if support is None else max(support, val)
                    elif kind == "wall":
                        wall = val
            if include_breakables:
                for b in self.breakables:
                    if not b.alive:
                        continue
                    if abs(b.pos.x - x) > 3 or abs(b.pos.z - z) > 3:
                        continue
                    res = self._push(("box",) + b.box(), x, y, z, r)
                    if res is not None:
                        x, y, z, kind, val = res
                        moved = True
                        if kind == "up":
                            support = val if support is None else max(support, val)
            if not moved:
                break
        return x, y, z, support, wall

    @staticmethod
    def _push(c, x, y, z, r):
        if c[0] == "box":
            _, x0, y0, z0, x1, y1, z1 = c
            cx = min(max(x, x0), x1)
            cy = min(max(y, y0), y1)
            cz = min(max(z, z0), z1)
            dx, dy, dz = x - cx, y - cy, z - cz
            d2 = dx * dx + dy * dy + dz * dz
            if d2 >= r * r:
                return None
            if d2 > 1e-8:
                d = math.sqrt(d2)
                if dy < 0 and y0 <= 1.0 and abs(dx) < 1e-6 and abs(dz) < 1e-6:
                    return None
                k = (r - d) / d
                nx, ny, nz = dx / d, dy / d, dz / d
                x += dx * k
                y += dy * k
                z += dz * k
            else:
                # центр внутри — выталкиваем по кратчайшей оси (вниз — только у висящих объектов)
                pens = [(x - x0 + r, -1, 0, 0), (x1 - x + r, 1, 0, 0),
                        (y1 - y + r, 0, 1, 0), (z - z0 + r, 0, 0, -1), (z1 - z + r, 0, 0, 1)]
                if y0 > 1.0:
                    pens.append((y - y0 + r, 0, -1, 0))
                p, nx, ny, nz = min(pens, key=lambda t: t[0])
                x += nx * p
                y += ny * p
                z += nz * p
            if ny > 0.6:
                return x, y, z, "up", y1
            if ny < -0.6:
                return x, y, z, "down", y0
            return x, y, z, "wall", (nx, nz)
        _, cx, cz, R, y0, y1 = c
        dx, dz = x - cx, z - cz
        dh = math.sqrt(dx * dx + dz * dz)
        if y > y1 + r or y < y0 - r:
            return None
        if dh >= R + r:
            return None
        if y > y1:
            # над крышкой
            if dh <= R:
                return x, y1 + r, z, "up", y1
            ex = dh - R
            ey = y - y1
            if ex * ex + ey * ey >= r * r:
                return None
        pen_side = R + r - dh
        pen_up = y1 + r - y
        if pen_up < pen_side and pen_up < r * 1.5:
            return x, y + pen_up, z, "up", y1
        if dh < 1e-6:
            dx, dz, dh = 1.0, 0.0, 1.0
        nx, nz = dx / dh, dz / dh
        return x + nx * pen_side, y, z + nz * pen_side, "wall", (nx, nz)

    def wire_support(self, x, y, z, max_above=0.6):
        """Если точка (лапы) чуть выше провода — вернуть высоту провода."""
        best = None
        for idx in self._near(x, z, 1.0, self.wire_grid):
            a, b = self.wires[idx]
            ab = b - a
            L2 = float(ab @ ab)
            if L2 < 1e-6:
                continue
            p = np.array([x, y, z])
            t = D.clamp(float((p - a) @ ab) / L2, 0.0, 1.0)
            q = a + ab * t
            dxz = math.hypot(p[0] - q[0], p[2] - q[2])
            dy = y - q[1]
            if dxz < 0.55 and -0.25 <= dy <= max_above:
                wy = float(q[1]) + 0.08
                best = wy if best is None else max(best, wy)
        return best

    def clamp_bounds(self, x, y, z):
        """Мягкая граница карты и потолок."""
        d = math.hypot(x, z)
        lim = self.R * 1.06
        if d > lim:
            k = lim / d
            x, z = x * k, z * k
        y = min(y, self.ceiling)
        return x, y, z

    # ── точки появления ──────────────────────────────────────────────────
    def is_open(self, x, z, r=2.0, max_h=None):
        if math.hypot(x, z) > self.R * 0.95:
            return False
        g = self.floor_y(x, z)
        if self.in_water(x, z):
            return False
        for idx in self._near(x, z, r, self.grid):
            c = self.colliders[idx]
            if c[0] == "box":
                if c[1] - r <= x <= c[4] + r and c[3] - r <= z <= c[6] + r and c[5] > g + 0.3:
                    return False
            else:
                if (x - c[1]) ** 2 + (z - c[2]) ** 2 <= (c[3] + r) ** 2 and c[5] > g + 0.3:
                    return False
        return True

    def random_open(self, rmax=None, rmin=0.0, tries=60, r=2.0):
        rmax = rmax or self.R * 0.85
        for _ in range(tries):
            a = self.rng.uniform(0, math.tau)
            d = math.sqrt(self.rng.uniform((rmin / rmax) ** 2, 1.0)) * rmax
            x, z = math.cos(a) * d, math.sin(a) * d
            if self.is_open(x, z, r) and not self.in_water(x, z):
                return x, z
        a = self.rng.uniform(0, math.tau)
        return math.cos(a) * rmin, math.sin(a) * rmin

    def team_anchor(self, team):
        """Точка базы команды: из карты или найденная автоматически (север/юг)."""
        team = team or "A"
        g = self.m["gen"]
        if "team_spawns" in g:
            return g["team_spawns"][team]
        if team in self._anchors:
            return self._anchors[team]
        sgn = 1 if team == "A" else -1
        best = None
        for frac in (0.74, 0.68, 0.62, 0.56, 0.5, 0.44):
            for ox in (0, 6, -6, 12, -12, 20, -20, 28, -28):
                z = sgn * self.R * frac
                if self.is_open(ox, z, 5.0) and self.is_open(ox + 6, z, 2.5) and self.is_open(ox - 6, z, 2.5):
                    best = (ox, z)
                    break
            if best:
                break
        if best is None:
            best = (0.0, sgn * self.R * 0.6)
        self._anchors[team] = best
        return best

    def team_spawn_points(self, n, team, air=0.05, spread=4.0):
        sx, sz = self.team_anchor(team)
        sgn = -1 if sz > 0 else 1
        pts = []
        for i in range(n):
            ox = (i - (n - 1) / 2) * spread
            x, z = sx + ox, sz + sgn * 6.0
            if not self.is_open(x, z, 1.2):
                for _ in range(12):
                    x2, z2 = x + self.rng.uniform(-6, 6), z + self.rng.uniform(-6, 6)
                    if self.is_open(x2, z2, 1.2):
                        x, z = x2, z2
                        break
            pts.append(Vec3(x, self.surface_y(x, z) + air, z))
        return pts

    def spawn_points(self, n, mode="br", team=None):
        pts = []
        if team is not None:
            return self.team_spawn_points(n, team)
        if mode == "duel":
            a0 = self.rng.uniform(0, math.tau)
            for i in range(n):
                a = a0 + math.pi * i
                x, z = math.cos(a) * self.R * 0.32, math.sin(a) * self.R * 0.32
                pts.append(Vec3(x, self.surface_y(x, z) + 14.0, z))
            return pts
        if mode == "waves_enemy":
            for i in range(n):
                a = self.rng.uniform(0, math.tau)
                d = self.R * self.rng.uniform(0.6, 0.85)
                x, z = math.cos(a) * d, math.sin(a) * d
                pts.append(Vec3(x, self.surface_y(x, z) + self.rng.uniform(12, 22), z))
            return pts
        if mode == "waves":
            x, z = self.random_open(self.R * 0.2)
            return [Vec3(x, self.surface_y(x, z) + 10.0, z)]
        if mode == "ground":
            # «Ковёр»: по кругу, но на земле и в открытых местах
            a0 = self.rng.uniform(0, math.tau)
            for i in range(n):
                a = a0 + math.tau * i / n
                x, z = math.cos(a) * self.R * 0.55, math.sin(a) * self.R * 0.55
                if not self.is_open(x, z, 1.5):
                    x, z = self.random_open(self.R * 0.7, self.R * 0.35, r=1.5)
                pts.append(Vec3(x, self.surface_y(x, z) + 0.05, z))
            return pts
        a0 = self.rng.uniform(0, math.tau)
        for i in range(n):
            a = a0 + math.tau * i / n + self.rng.uniform(-0.12, 0.12)
            d = self.R * self.rng.uniform(0.45, 0.68)
            x, z = math.cos(a) * d, math.sin(a) * d
            pts.append(Vec3(x, self.surface_y(x, z) + self.rng.uniform(10, 18), z))
        return pts

    def zone_name_at(self, x, z):
        for zn in self.zones:
            cx, cz = zn["center"]
            w, d = zn["size"]
            if abs(x - cx) <= w / 2 and abs(z - cz) <= d / 2:
                return zn["name"]
        return ""

    # ═════════════════════════════════════════════════════════════════════
    #  РЕЛЬЕФ И ОБЩИЕ СЛОИ
    # ═════════════════════════════════════════════════════════════════════
    def _grid_xz(self):
        xs = np.linspace(-self.E, self.E, self.N + 1)
        return np.meshgrid(xs, xs, indexing="ij")

    def _terrain_base(self):
        g = self.m["gen"]
        if "noise_amp" in g:
            cells = 2 * self.E * g.get("noise_scale", 0.02)
            n = fbm(self.N, cells, 3, self.nrng)
            X, Z = self._grid_xz()
            dist = np.sqrt(X ** 2 + Z ** 2)
            # чем дальше от центра — тем выше (естественная чаша)
            rim = np.clip((dist - self.R * 0.9) / (self.R * 0.5), 0, 1) ** 1.5 * 22.0
            self.H = n * g["noise_amp"] + rim
            # центр карты чуть выровнять
            flat = np.clip(1 - dist / (self.R * 0.22), 0, 1)
            self.H *= (1 - 0.7 * flat)

    def _carve_disc(self, x, z, r, depth, smooth=0.35):
        X, Z = self._grid_xz()
        d = np.sqrt((X - x) ** 2 + (Z - z) ** 2) / r
        k = np.clip(1 - d, 0, 1)
        k = np.clip(k / smooth, 0, 1)
        k = k * k * (3 - 2 * k)
        self.H = self.H * (1 - k) + (-depth) * k

    def _flatten_disc(self, x, z, r, h):
        X, Z = self._grid_xz()
        d = np.sqrt((X - x) ** 2 + (Z - z) ** 2) / r
        k = np.clip(1.4 - d, 0, 1)
        k = k * k * (3 - 2 * k)
        self.H = self.H * (1 - k) + h * k

    def _build_terrain_mesh(self):
        N, E = self.N, self.E
        xs = np.linspace(-E, E, N + 1)
        X, Z = np.meshgrid(xs, xs, indexing="ij")
        V = np.stack([X.ravel(), self.H.ravel(), Z.ravel()], axis=1)
        tris = []
        for i in range(N):
            for j in range(N):
                a = i * (N + 1) + j
                b = (i + 1) * (N + 1) + j
                tris.append((a, a + 1, b + 1))
                tris.append((a, b + 1, b))
        base = np.array(M.rgba(self.m["ground"])[:3])
        jitter = self.nrng.uniform(-0.05, 0.05, len(V))[:, None]
        h = V[:, 1:2]
        cols = np.clip(base[None, :] * (1 + jitter + h * 0.008), 0, 1)
        if self.map_id == "canyon":
            pal = [np.array(M.rgba(c)[:3]) for c in self.m["palette"]]
            band = ((V[:, 1] + 40) / 3.5).astype(int) % len(pal)
            steep = np.clip((-V[:, 1] - 2) / 8, 0, 1)[:, None]
            stripe = np.array([pal[k] for k in band])
            cols = cols * (1 - steep) + stripe * steep
        if self.map_id in ("lake", "night"):
            low = np.clip((-V[:, 1] + 0.5) / 2.5, 0, 1)[:, None]
            sand = np.array(M.rgba("#8a7a5a")[:3]) if self.map_id == "lake" else np.array(M.rgba("#1d2b22")[:3])
            cols = cols * (1 - low) + sand * low
        C = np.concatenate([cols, np.ones((len(V), 1))], axis=1)
        tb = M.MeshBuilder().add_raw(V, np.array(tris), C)
        self.terrain = M.E(tb.build(), parent=self.root)

    def _flush_meshes(self):
        self.static_parts = []
        if not self.mb.empty():
            for mesh in self.mb.build_chunks(60000):
                self.static_parts.append(M.E(mesh, parent=self.root))
        if not self.glow.empty():
            for mesh in self.glow.build_chunks(60000):
                self.static_parts.append(M.E(mesh, parent=self.root, emissive=1.0))
        if self.water and not self.custom_water:
            wb = M.MeshBuilder()
            for wx, wz, wr, wy in self.water:
                wb.add("disc", (wx, wy, wz), (wr * 2, 1, wr * 2), color=self.m["gen"].get("water", "#3b6b8a"))
            w = M.E(wb.build(), parent=self.root, emissive=0.25, alpha=0.82)
            self.extra_entities.append(w)

    def _build_sky(self):
        m = self.m
        self.sky = M.build_sky(self.root, top=m["sky_top"], bottom=m["sky_bottom"], horizon=m["fog"], radius=700)
        rng = self.rng
        if m.get("time") == "night":
            sb = M.MeshBuilder()
            n = int(m["gen"].get("stars", 300) * max(0.5, self.decor_k))
            for _ in range(n):
                a = rng.uniform(0, math.tau)
                el = rng.uniform(0.12, 1.45)
                d = 650
                p = (math.cos(a) * math.cos(el) * d, math.sin(el) * d, math.sin(a) * math.cos(el) * d)
                s = rng.uniform(1.2, 3.4)
                sb.add("box", p, s, (rng.uniform(0, 90), rng.uniform(0, 90), 0),
                       color=rng.choice(["#ffffff", "#c7d2fe", "#fde68a", "#e0f2fe"]))
            st = M.E(sb.build(), parent=self.root, emissive=1.0, fog=False)
            st.setBin("background", 1)
            st.setDepthWrite(False)
            self.extra_entities.append(st)
            if m["gen"].get("moon"):
                moon = M.E(M.MeshBuilder().add("sphere_hi", (0, 0, 0), 1, color="#f8fafc").build(),
                           parent=self.root, pos=(-260, 300, 420), scale=90, emissive=1.0, fog=False)
                moon.setBin("background", 2)
                moon.setDepthWrite(False)
                halo = M.E(M.MeshBuilder().add("sphere_hi", (0, 0, 0), 1, color="#a5b4fc").build(),
                           parent=self.root, pos=(-260, 300, 420), scale=150, emissive=1.0, fog=False, alpha=0.12)
                halo.setBin("background", 1)
                self.extra_entities += [moon, halo]
        elif m.get("time") in ("day", "sunset", "overcast", "fog"):
            cb = M.MeshBuilder()
            n = 26 if m.get("time") != "overcast" else 40
            ccol = "#ffffff" if m.get("time") != "sunset" else "#fed7aa"
            if m.get("time") in ("overcast", "fog"):
                ccol = "#e2e8f0"
            for _ in range(int(n * max(0.5, self.decor_k))):
                a = rng.uniform(0, math.tau)
                d = rng.uniform(120, 420)
                cx, cz = math.cos(a) * d, math.sin(a) * d
                cy = self.ceiling + rng.uniform(40, 110)
                for k in range(rng.randint(3, 6)):
                    s = rng.uniform(18, 40)
                    cb.add("sphere", (cx + rng.uniform(-30, 30), cy + rng.uniform(-4, 6), cz + rng.uniform(-18, 18)),
                           (s * 1.6, s * 0.45, s), color=ccol)
            cl = M.E(cb.build(), parent=self.root, emissive=0.65, alpha=0.88)
            cl.set_shader_input("fog_mul", 0.35)
            self.extra_entities.append(cl)
            if m.get("time") == "sunset":
                sun = M.E(M.MeshBuilder().add("sphere_hi", (0, 0, 0), 1, color="#fdba74").build(),
                          parent=self.root, pos=(-380, 70, -420), scale=70, emissive=1.0, fog=False)
                sun.setBin("background", 2)
                sun.setDepthWrite(False)
                self.extra_entities.append(sun)

    def _apply_light(self):
        m = self.m
        night = m.get("time") == "night"
        fd = min(m["fog_density"], 0.0135) * self.q["fog_mul"]
        M.set_lighting(sun_dir=m["sun_dir"], sun_col=m["light"], amb_col=m["ambient"], fog_col=m["fog"],
                       fog_density=fd, sun_power=1.25 if night else 0.95, amb_power=2.3 if night else 1.15)
        try:
            from ursina import window
            window.color = M.col(m["fog"])
        except Exception:
            pass

    # ── ящики и пикапы ────────────────────────────────────────────────────
    def _spot(self, prefer_roof=0.3):
        rng = self.rng
        if self.roofs and rng.random() < prefer_roof:
            x0, z0, x1, z1, top = rng.choice(self.roofs)
            if x1 - x0 > 3 and z1 - z0 > 3:
                x = rng.uniform(x0 + 1.2, x1 - 1.2)
                z = rng.uniform(z0 + 1.2, z1 - 1.2)
                if math.hypot(x, z) < self.R * 0.95 and abs(self.surface_y(x, z) - top) < 0.6:
                    return x, top, z
        if self.free_spots and rng.random() < 0.5:
            x, z = rng.choice(self.free_spots)
            x += rng.uniform(-2, 2)
            z += rng.uniform(-2, 2)
            if self.is_open(x, z, 1.2):
                return x, self.floor_y(x, z), z
        x, z = self.random_open(self.R * 0.9, 0.0, r=1.5)
        return x, self.floor_y(x, z), z

    def _place_breakables(self):
        respawn = self.mode != "duel"
        for kind, n in self.m["breakables"].items():
            for _ in range(n):
                x, y, z = self._spot(0.35)
                self.breakables.append(Breakable(self, kind, x, y, z, self.rng.uniform(0, 360), respawn))

    def _place_pickups(self):
        kinds = ["feather", "feather", "medkit", "medkit", "stamina", "shield"]
        for i in range(self.m["pickups"]):
            x, y, z = self._spot(0.25)
            self.pickups.append(Pickup(self, kinds[i % len(kinds)], x, y, z, respawn=True))

    def drop_pickup(self, kind, pos):
        p = Pickup(self, kind, pos.x, self.surface_y(pos.x, pos.z, below=pos.y + 0.5), pos.z, respawn=False, life=20.0)
        self.pickups.append(p)
        return p

    def roll_drop(self, kind):
        drops = D.BREAKABLES[kind]["drops"]
        r = self.rng.random()
        acc = 0.0
        for k, p in drops.items():
            acc += p
            if r <= acc:
                return k
        return None

    # ── кадр ─────────────────────────────────────────────────────────────
    def update(self, dt, cam_pos=None):
        self._cull_t -= dt
        if cam_pos is not None and self._cull_t <= 0:
            # дальние ящики и пикапы не рисуем и не анимируем
            self._cull_t = 0.3
            vd = self.q.get("view_dist", 260.0) * 0.55
            vd2 = vd * vd
            cx, cz = cam_pos.x, cam_pos.z
            for b in self.breakables:
                far = (b.pos.x - cx) ** 2 + (b.pos.z - cz) ** 2 > vd2
                if far != getattr(b, "far", False):
                    b.far = far
                    b.e.visible = not far
            for p in self.pickups:
                p.far = (p.base.x - cx) ** 2 + (p.base.z - cz) ** 2 > vd2
                p.e.visible = not p.far
                p.ring.visible = not p.far
        for b in self.breakables:
            b.update(dt)
        alive = []
        for p in self.pickups:
            p.update(dt)
            if not p.respawn and not p.alive:
                p.remove()
                continue
            alive.append(p)
        self.pickups = alive
        if self.statue is not None:
            self.statue_t = getattr(self, "statue_t", 0.0) + dt
        if cam_pos is not None and self.effects is not None:
            self._ambient(dt, cam_pos)

    def _ambient(self, dt, cam):
        kind = self.m.get("particles")
        q = self.q["particles"]
        if not self.q.get("ambient", True):
            return
        rate = {"dust": 10, "sand": 18, "fireflies": 9, "smoke": 4, "mist": 5, "snow": 26}.get(kind, 0) * q
        self._amb_t += dt * rate
        c = self.m.get("particle_color", "#ffffff")
        while self._amb_t >= 1.0:
            self._amb_t -= 1.0
            p = Vec3(cam.x + random.uniform(-28, 28), cam.y + random.uniform(-10, 12), cam.z + random.uniform(-28, 28))
            if kind == "dust":
                self.effects.mote(p, c, 0.08, 5.0, (random.uniform(-0.6, 0.6), random.uniform(-0.1, 0.3),
                                                     random.uniform(-0.6, 0.6)), 0.5)
            elif kind == "sand":
                self.effects.mote(p, c, 0.07, 3.0, (random.uniform(3, 6), random.uniform(-0.2, 0.3),
                                                     random.uniform(1, 3)), 0.55)
            elif kind == "fireflies":
                g = self.ground_y(p.x, p.z)
                p.y = g + random.uniform(0.5, 6)
                self.effects.mote(p, c, 0.14, 5.0, (random.uniform(-0.4, 0.4), random.uniform(-0.2, 0.3),
                                                     random.uniform(-0.4, 0.4)), 0.95)
            elif kind == "smoke":
                self.effects.mote(p, c, 1.6, 6.0, (0.8, 0.5, 0.2), 0.18, mesh="sphere")
            elif kind == "mist":
                g = self.ground_y(p.x, p.z)
                p.y = g + random.uniform(0.5, 4)
                self.effects.mote(p, c, 3.5, 7.0, (0.4, 0.05, 0.2), 0.14, mesh="sphere")
            elif kind == "snow":
                p.y = cam.y + random.uniform(4, 16)
                self.effects.mote(p, c, 0.09, 6.0, (random.uniform(0.2, 0.8), random.uniform(-2.2, -1.4),
                                                     random.uniform(-0.2, 0.4)), 0.9)

    def destroy(self):
        for p in self.pickups:
            p.remove()
        self.pickups = []
        destroy(self.root)

    # ── миникарта ─────────────────────────────────────────────────────────
    def minimap_image(self, size=256):
        from PIL import Image, ImageDraw
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        dr = ImageDraw.Draw(img)
        R = self.R * 1.08
        k = size / (2 * R)

        def P(x, z):
            return ((x + R) * k, (R - z) * k)

        def C(h, a=255):
            r, g, b = D.hex_to_rgb(h)
            return (int(r * 255), int(g * 255), int(b * 255), a)

        dr.ellipse([P(-self.R, self.R), P(self.R, -self.R)], fill=C(D.shade(self.m["ground"], 0.1), 235))
        for wx, wz, wr, wy in self.water:
            dr.ellipse([P(wx - wr, wz + wr), P(wx + wr, wz - wr)], fill=C("#3b82f6", 220))
        for c in self.colliders:
            if c[0] == "box":
                x0, z0, x1, z1 = c[1], c[3], c[4], c[6]
                if (x1 - x0) * (z1 - z0) < 0.6:
                    continue
                shade = D.clamp(0.35 + c[5] / 60.0, 0.35, 0.95)
                g = int(255 * shade)
                dr.rectangle([P(x0, z1), P(x1, z0)], fill=(g, g, int(g * 1.05) if g < 243 else 255, 240))
            else:
                x, z, r = c[1], c[2], c[3]
                if r < 0.6:
                    continue
                shade = D.clamp(0.35 + c[5] / 60.0, 0.35, 0.95)
                g = int(255 * shade)
                dr.ellipse([P(x - r, z + r), P(x + r, z - r)], fill=(int(g * 0.9), g, int(g * 0.9), 230))
        for a, b in self.wires:
            dr.line([P(a[0], a[2]), P(b[0], b[2])], fill=(30, 30, 40, 200), width=1)
        return img

    # ═════════════════════════════════════════════════════════════════════
    #  ГЕНЕРАТОРЫ КАРТ
    # ═════════════════════════════════════════════════════════════════════

    def _statue(self, bird_id, x, z, gold=True, scale=3.2):
        base = M.deco_statue_base(self.mb, x, z, 3.0, "#a8a29e" if gold else "#78716c")
        self.add_cols(base)
        top = 3.0 * 1.3
        if gold:
            cols = {"body": "#d4a017", "belly": "#f5c542", "wing": "#b8860b", "beak": "#fde68a",
                    "accent": "#ffe08a", "glow": None, "particles": []}
        else:
            cols = {"body": "#6b6b70", "belly": "#8a8a90", "wing": "#58585e", "beak": "#9a9aa0",
                    "accent": "#7c7c84", "glow": None, "particles": []}
        st = M.BirdModel(bird_id, 0, False, colors=cols, parent=self.root, particles=False, statue=True)
        st.position = (x, top, z)
        st.scale = scale
        st.rotation_y = self.rng.uniform(0, 360)
        for wp, s in st.wings:
            wp.rotation = (0, s * 20, s * -10)
        for pivot, toes in st.legs:
            pivot.scale_y = 1.0
        if st.halo is not None:
            st.halo.visible = False
        if gold:
            for p in st.parts:
                p.set_shader_input("emissive", 0.18)
        self.add_col(("cyl", x, z, st.radius * scale * 0.7, top, top + st.height * scale))
        self.statue = st
        return st

    # ── Крыши Магистральска ──────────────────────────────────────────────
    def _gen_city(self):
        g = self.m["gen"]
        rng = self.rng
        pal = self.m["palette"]
        block, street, alley = g["block"], g["street"], g["alley"]
        av = g["avenue_width"] / 2
        hmin, hmax = g["height"]
        pitch = block + street
        n = int(self.R // pitch) + 1
        mb, gl = self.mb, self.glow
        # проспект и тротуары
        mb.add("box", (0, 0.02, 0), (av * 2, 0.04, self.R * 2.2), color="#1f232c")
        for z in np.arange(-self.R, self.R, 8):
            mb.add("box", (0, 0.05, z), (0.35, 0.03, 3.5), color="#e5e7eb")
        water_left = g.get("water_towers", 0)
        for gx in range(-n, n + 1):
            for gz in range(-n, n + 1):
                cx = gx * pitch
                cz = gz * pitch
                x0, x1 = cx - block / 2, cx + block / 2
                z0, z1 = cz - block / 2, cz + block / 2
                if x1 > -av - 1 and x0 < av + 1:
                    continue
                if math.hypot(cx, cz) > self.R * 0.92:
                    continue
                if math.hypot(cx, cz) < 18:
                    continue
                mb.add("box", (cx, 0.12, cz), (block + 2.0, 0.24, block + 2.0), color="#4b5563")
                # делим квартал на 1–4 дома
                splits_x = [x0, x1] if rng.random() < 0.45 else [x0, (x0 + x1) / 2 - alley / 2,
                                                                  (x0 + x1) / 2 + alley / 2, x1]
                splits_z = [z0, z1] if rng.random() < 0.45 else [z0, (z0 + z1) / 2 - alley / 2,
                                                                  (z0 + z1) / 2 + alley / 2, z1]
                for ix in range(0, len(splits_x), 2):
                    for iz in range(0, len(splits_z), 2):
                        bx0, bx1 = splits_x[ix], splits_x[ix + 1]
                        bz0, bz1 = splits_z[iz], splits_z[iz + 1]
                        w, d = bx1 - bx0, bz1 - bz0
                        dist = math.hypot(cx, cz) / self.R
                        h = rng.uniform(hmin, hmax) * (0.55 + 0.6 * (1 - dist)) if rng.random() < 0.85 \
                            else rng.uniform(hmin, hmin + 6)
                        h = round(h / 3.2) * 3.2 + 0.4
                        col = rng.choice(pal)
                        bx, bz = (bx0 + bx1) / 2, (bz0 + bz1) / 2
                        cols = M.deco_building(mb, gl, bx, bz, w, d, h, col, rng, base_y=0.24,
                                               roof="flat" if rng.random() < 0.85 else "pitched",
                                               lit=0.18, window_col="#fde68a")
                        self.add_cols(cols)
                        top = 0.24 + h + 0.5
                        self.roofs.append((bx - w / 2 + 0.5, bz - d / 2 + 0.5, bx + w / 2 - 0.5, bz + d / 2 - 0.5, top))
                        if water_left > 0 and rng.random() < 0.08 and w > 8:
                            water_left -= 1
                            self.add_cols(M.deco_water_tower(mb, bx, top, bz))
                # фонари у кварталов
                if rng.random() < 0.5 * self.decor_k:
                    lx, lz = x0 - street / 2 + 0.6, cz
                    self.add_cols(M.deco_lamp(mb, gl, lx, 0, lz, 6.5, "#fde68a", (1, 0)))
                self.free_spots.append((cx + pitch / 2, cz))
        # фонари вдоль проспекта
        for z in np.arange(-self.R * 0.85, self.R * 0.85, 18):
            for sx in (1, -1):
                self.add_cols(M.deco_lamp(mb, gl, sx * (av - 1), 0, z, 7.5, "#fde68a", (-sx, 0)))
        # скамейки и киоски на проспекте
        for i in range(int(8 * self.decor_k)):
            z = rng.uniform(-self.R * 0.8, self.R * 0.8)
            if abs(z) < 14:
                continue
            x = rng.choice([-1, 1]) * (av - 4)
            mb.add("box", (x, 1.4, z), (3, 2.8, 2.4), color=rng.choice(["#b91c1c", "#1d4ed8", "#15803d"]))
            mb.add("box", (x, 2.95, z), (3.6, 0.3, 3.0), color="#e5e7eb")
            self.add_col(("box", x - 1.5, 0, z - 1.2, x + 1.5, 3.1, z + 1.2))
        # площадь со статуей феникса
        mb.add("cyl12", (0, 0.0, 0), (34, 0.3, 34), color="#57534e")
        mb.add("ring", (0, 0.32, 0), (16.5, 1, 16.5), color="#a8a29e")
        self._statue("phoenix", 0, 0, gold=True, scale=3.4)
        for zz in np.arange(-self.R, self.R, 4):
            self.free_spots.append((self.rng.uniform(-av + 3, av - 3), zz))

    # ── Каньон Каркуш ─────────────────────────────────────────────────────
    def _gen_canyon(self):
        g = self.m["gen"]
        rng = self.rng
        pal = self.m["palette"]
        mb = self.mb
        X, Z = self._grid_xz()
        # щелевые каньоны: углубления вдоль ломаных
        for k in range(g["slot_canyons"]):
            a = rng.uniform(0, math.pi)
            off = rng.uniform(-self.R * 0.5, self.R * 0.5)
            dx, dz = math.cos(a), math.sin(a)
            nx, nz = -dz, dx
            dist_line = np.abs((X - nx * off) * nx + (Z - nz * off) * nz)
            along = (X * dx + Z * dz)
            wig = np.sin(along * 0.05 + k) * 5.0
            dl = np.abs(dist_line - wig)
            width = rng.uniform(5.0, 8.0)
            kk = np.clip(1 - dl / width, 0, 1)
            kk = np.clip(kk * 2.2, 0, 1)
            inside = np.sqrt(X ** 2 + Z ** 2) < self.R * 0.95
            self.H = np.where(inside, self.H - kk * g["slot_depth"], self.H)
        # оазисы: только на ровном месте, не над щелевым каньоном (v3.10 — раньше вода висела над ним)
        for i in range(g["oases"]):
            r = rng.uniform(9, 13)
            rc = (r + 1.5) / 0.65          # радиус чаши: вся вода лежит на полной глубине
            best, best_lo = None, -1e9
            for t in range(48):
                ang = i / g["oases"] * math.tau + rng.uniform(-0.6, 0.6)
                d = self.R * rng.uniform(0.3, 0.62)
                ox, oz = math.cos(ang) * d, math.sin(ang) * d
                if any(math.hypot(ox - wx, oz - wz) < rc + wr + 8 for wx, wz, wr, _ in self.water):
                    continue
                near = (X - ox) ** 2 + (Z - oz) ** 2 < (rc + 5) ** 2
                lo = float(self.H[near].min()) if near.any() else 0.0
                if lo > best_lo:
                    best, best_lo = (ox, oz), lo
                if lo > -4.0:
                    break
            ox, oz = best
            if best_lo <= -4.0:
                # всё же задели каньон — засыпаем его под оазисом
                self._flatten_disc(ox, oz, rc + 4, 0.0)
            # уровень воды — ниже самой низкой точки берега: вода не выплёскивается и не висит
            rim_lo = min(self.ground_y(ox + math.cos(a2) * rc, oz + math.sin(a2) * rc)
                         for a2 in np.linspace(0, math.tau, 24, endpoint=False))
            wy = rim_lo - 0.7
            self._carve_disc(ox, oz, rc, 2.3 - rim_lo, 0.35)
            rw = r
            for k in range(16):
                a2 = k / 16 * math.tau
                dd = r * 0.6
                while dd < rc and self.ground_y(ox + math.cos(a2) * dd, oz + math.sin(a2) * dd) < wy:
                    dd += 0.5
                rw = max(rw, dd)
            self.water.append((ox, oz, rw + 0.6, wy))
            for j in range(7):
                a2 = rng.uniform(0, math.tau)
                px, pz = ox + math.cos(a2) * (rw + 2.5), oz + math.sin(a2) * (rw + 2.5)
                self.add_cols(M.deco_palm(mb, px, self.ground_y(px, pz), pz, rng.uniform(7, 11), rng))
            self.free_spots.append((ox + rw + 5, oz))
        self._flatten_disc(0, 0, 18, 0.0)
        # месы
        placed = []
        for i in range(g["mesas"]):
            for _ in range(30):
                a = rng.uniform(0, math.tau)
                d = self.R * rng.uniform(0.22, 0.85)
                x, z = math.cos(a) * d, math.sin(a) * d
                r = rng.uniform(8, 15)
                if all(math.hypot(x - px, z - pz) > r + pr + 8 for px, pz, pr in placed) and \
                        all(math.hypot(x - wx, z - wz) > r + wr + 6 for wx, wz, wr, _ in self.water):
                    placed.append((x, z, r))
                    h = rng.uniform(*g["mesa_height"])
                    y0 = self.ground_y(x, z) - 1
                    cols = [rng.choice(pal) for _ in range(3)]
                    self.add_cols(M.deco_mesa(mb, x, y0, z, r, h, cols, rng))
                    self.roofs.append((x - r * 0.6, z - r * 0.6, x + r * 0.6, z + r * 0.6, y0 + h + 0.6))
                    break
        # пальмы и камни
        for i in range(int(g["palms"] * 0.5 * self.decor_k)):
            x, z = self.random_open(self.R * 0.9, 10, r=3)
            self.add_cols(M.deco_palm(mb, x, self.ground_y(x, z), z, rng.uniform(6, 10), rng))
        for i in range(int(g["rocks"] * self.decor_k)):
            x, z = self.random_open(self.R * 0.95, 8, r=2)
            s = rng.uniform(1.0, 3.2)
            self.add_cols(M.deco_rock(mb, x, self.ground_y(x, z) - 0.3, z, s, rng.choice(["#a8562a", "#8b4a24", "#b8703e"]), rng))
        # кактусы
        for i in range(int(24 * self.decor_k)):
            x, z = self.random_open(self.R * 0.9, 6, r=2)
            y = self.ground_y(x, z)
            h = rng.uniform(2.5, 4.5)
            mb.add("cyl8", (x, y, z), (0.7, h, 0.7), color="#4d7c0f")
            for sx in (1, -1):
                if rng.random() < 0.7:
                    mb.add("cyl8", (x + sx * 0.6, y + h * 0.45, z), (0.45, 0.4, 0.45), (0, 0, 90 * sx), color="#4d7c0f")
                    mb.add("cyl8", (x + sx * 0.85, y + h * 0.45, z), (0.45, h * 0.35, 0.45), color="#4d7c0f")
            self.add_col(("cyl", x, z, 0.9, y, y + h))
        self._statue("crow", 0, 0, gold=False, scale=3.6)
        for i in range(20):
            self.free_spots.append(self.random_open(self.R * 0.8, 12, r=3))

    # ── Неоновая Чаща ─────────────────────────────────────────────────────
    def _gen_night(self):
        g = self.m["gen"]
        rng = self.rng
        mb, gl = self.mb, self.glow
        pal = self.m["palette"]
        self._flatten_disc(0, 0, 16, 0.0)
        # поляна в центре: каменный круг
        for i in range(10):
            a = i / 10 * math.tau
            x, z = math.cos(a) * 11, math.sin(a) * 11
            mb.add("box", (x, 1.6, z), (1.4, 3.2 + (i % 3) * 0.8, 0.9), (0, -math.degrees(a), 0), color="#475569")
            self.add_col(("cyl", x, z, 0.9, 0, 3.6 + (i % 3) * 0.8))
        for i in range(int(g["trees"] * self.decor_k)):
            x, z = self.random_open(self.R * 1.05, 14, r=2.5)
            h = rng.uniform(*g["tree_height"])
            self.add_cols(M.deco_pine(mb, x, self.ground_y(x, z) - 0.2, z, h, rng.choice(pal), "#2a1d14"))
            if rng.random() < 0.25:
                self.roofs.append((x - 0.6, z - 0.6, x + 0.6, z + 0.6, self.ground_y(x, z) + h * 0.95))
        for i in range(int(g["mushrooms"] * self.decor_k)):
            x, z = self.random_open(self.R * 0.95, 6, r=1.0)
            s = rng.uniform(0.6, 2.2) if rng.random() < 0.85 else rng.uniform(3.0, 5.0)
            self.add_cols(M.deco_mushroom(mb, gl, x, self.ground_y(x, z), z, s, rng.choice(g["mushroom_colors"])))
        for i in range(int(g["rocks"] * self.decor_k)):
            x, z = self.random_open(self.R * 0.95, 8, r=2)
            self.add_cols(M.deco_rock(mb, x, self.ground_y(x, z) - 0.3, z, rng.uniform(1, 3), "#334155", rng))
        # ручей-озерцо
        ox, oz = self.random_open(self.R * 0.6, self.R * 0.3, r=10)
        self._carve_disc(ox, oz, 16, 1.8, 0.5)
        self.water.append((ox, oz, 11, -0.6))
        self.m = dict(self.m)
        self.m["gen"] = dict(self.m["gen"])
        self.m["gen"]["water"] = "#1e3a8a"
        for i in range(20):
            self.free_spots.append(self.random_open(self.R * 0.8, 10, r=3))

    # ── Депо Магистраль ───────────────────────────────────────────────────
    def _gen_depot(self):
        g = self.m["gen"]
        rng = self.rng
        mb, gl = self.mb, self.glow
        pal = self.m["palette"]
        lanes = g["lanes"]
        widths = [g["lane_width"][k] for k in lanes]
        total = sum(widths)
        x = -total / 2
        L = self.R * 0.95
        track_xs = []
        for kind, w in zip(lanes, widths):
            cx = x + w / 2
            if kind == "platform":
                mb.add("box", (cx, 0.5, 0), (w, 1.0, L * 1.8), color="#9ca3af")
                mb.add("box", (cx - w / 2 + 0.25, 1.01, 0), (0.4, 0.02, L * 1.8), color="#facc15")
                mb.add("box", (cx + w / 2 - 0.25, 1.01, 0), (0.4, 0.02, L * 1.8), color="#facc15")
                self.add_col(("box", cx - w / 2, -1, -L * 0.9, cx + w / 2, 1.0, L * 0.9))
                # навесы на платформах
                for zz in np.arange(-L * 0.7, L * 0.7, 26):
                    for sz in (-6, 6):
                        mb.add("cyl", (cx, 1.0, zz + sz), (0.3, 4.5, 0.3), color="#475569")
                    mb.add("box", (cx, 5.6, zz), (w * 0.9, 0.3, 16), (0, 0, 4), color="#1e3a8a")
                    self.add_col(("box", cx - w * 0.45, 5.4, zz - 8, cx + w * 0.45, 5.8, zz + 8))
                    self.roofs.append((cx - w * 0.4, zz - 7, cx + w * 0.4, zz + 7, 5.8))
                for zz in np.arange(-L * 0.75, L * 0.75, 34):
                    self.free_spots.append((cx, zz + 12))
            else:
                track_xs.append(cx)
                mb.add("box", (cx, 0.06, 0), (w * 0.9, 0.12, L * 1.9), color="#57534e")
                for sx in (-0.75, 0.75):
                    mb.add("box", (cx + sx, 0.3, 0), (0.14, 0.2, L * 1.9), color="#9ca3af")
                step = 1.6 if self.decor_k > 0.7 else 2.6
                for zz in np.arange(-L * 0.95, L * 0.95, step):
                    mb.add("box", (cx, 0.15, zz), (2.4, 0.14, 0.35), color="#5b4636")
            x += w
        # вагоны
        for i in range(g["wagons"]):
            cx = rng.choice(track_xs)
            for _ in range(10):
                zz = rng.uniform(-L * 0.75, L * 0.75)
                ok = all(not (abs(c[1] + 1.5 - cx) < 1.0 and abs((c[3] + c[6]) / 2 - zz) < g["wagon_len"] + 2)
                         for c in self.colliders if c[0] == "box")
                if ok:
                    kind = rng.choice(["passenger", "freight", "tank"])
                    col = rng.choice(pal)
                    if kind == "tank":
                        mb.add("cyl12", (cx, 2.4, zz - g["wagon_len"] / 2), (3.0, g["wagon_len"], 3.0), (90, 0, 0),
                               color="#27272a")
                        mb.add("box", (cx, 0.7, zz), (2.4, 0.8, g["wagon_len"] * 0.95), color="#18181b")
                        self.add_col(("box", cx - 1.5, 0, zz - g["wagon_len"] / 2, cx + 1.5, 3.9, zz + g["wagon_len"] / 2))
                        self.roofs.append((cx - 0.6, zz - 5, cx + 0.6, zz + 5, 3.9))
                    else:
                        self.add_cols(M.deco_wagon(mb, gl, cx, 0.3, zz, g["wagon_len"], col, "z", True, kind))
                        self.roofs.append((cx - 1.2, zz - 6, cx + 1.2, zz + 6, 0.3 + 1.0 + 3.6 + 0.4))
                    break
        # контейнеры за путями
        side_x = total / 2 + 10
        for i in range(g["containers"]):
            sx = rng.choice([-1, 1])
            zz = rng.uniform(-L * 0.7, L * 0.7)
            xx = sx * (side_x + rng.uniform(0, 30))
            if math.hypot(xx, zz) > self.R * 0.85:
                continue
            levels = rng.randint(1, 3)
            for lv in range(levels):
                self.add_cols(M.deco_container(mb, xx, lv * 2.6, zz, rng.choice(pal), "z", 12.0))
            self.roofs.append((xx - 1.0, zz - 5, xx + 1.0, zz + 5, levels * 2.6))
        # фонари
        for i in range(g["lamps"]):
            xx = rng.choice([-1, 1]) * (total / 2 + 3)
            zz = -L * 0.8 + i * (L * 1.6 / g["lamps"])
            self.add_cols(M.deco_lamp(mb, gl, xx, 0, zz, 9.0, "#fef9c3", (-1 if xx > 0 else 1, 0)))
        # светофоры
        for i in range(g["signals"]):
            xx = rng.choice(track_xs) + 1.9
            zz = rng.uniform(-L * 0.8, L * 0.8)
            mb.add("cyl", (xx, 0, zz), (0.2, 5.0, 0.2), color="#1f2937")
            mb.add("box", (xx, 5.0, zz), (0.6, 1.4, 0.5), color="#111827")
            gl.add("sphere", (xx, 5.35, zz + 0.27), 0.3, color="#ef4444" if rng.random() < 0.5 else "#22c55e")
            self.add_col(("cyl", xx, zz, 0.4, 0, 5.7))
        # вокзал
        if g.get("station"):
            sz = -self.R * 0.72
            cols = M.deco_building(mb, gl, 0, sz, 46, 16, 12, "#a16207", rng, base_y=0, roof="flat", lit=0.4)
            self.add_cols(cols)
            mb.add("box", (0, 14.5, sz), (10, 5, 6), color="#92400e")
            gl.add("cyl12", (0, 14.5, sz + 3.05), (3.2, 0.1, 3.2), (90, 0, 0), color="#fef3c7")
            mb.add("hemi", (0, 17, sz), (9, 6, 9), color="#15803d")
            self.add_col(("box", -5, 12, sz - 3, 5, 17, sz + 3))
            self.add_col(("cyl", 0, sz, 4.5, 17, 20))
            self.roofs.append((-22, sz - 7, 22, sz + 7, 12.5))
        # ограждение по периметру
        if g.get("fence"):
            n = 48
            rr = self.R * 0.98
            for i in range(n):
                a0 = i / n * math.tau
                a1 = (i + 1) / n * math.tau
                pa = np.array([math.cos(a0) * rr, 0, math.sin(a0) * rr])
                pb = np.array([math.cos(a1) * rr, 0, math.sin(a1) * rr])
                M.deco_fence(mb, pa, pb, 2.6, "#64748b")
        for i in range(10):
            self.free_spots.append(self.random_open(self.R * 0.8, 8, r=3))

    # ── Озеро Туманов ─────────────────────────────────────────────────────
    def _gen_lake(self):
        g = self.m["gen"]
        rng = self.rng
        mb = self.mb
        lakes = []
        for i in range(g["lakes"]):
            for _ in range(40):
                a = rng.uniform(0, math.tau)
                d = self.R * rng.uniform(0.15, 0.62)
                x, z = math.cos(a) * d, math.sin(a) * d
                r = rng.uniform(*g["lake_radius"])
                if all(math.hypot(x - lx, z - lz) > r + lr + 10 for lx, lz, lr in lakes):
                    lakes.append((x, z, r))
                    break
        for x, z, r in lakes:
            self._carve_disc(x, z, r + 6, 2.6, 0.45)
            self.water.append((x, z, r + 1.5, -0.9))
        # камыш
        rb = M.MeshBuilder()
        for i in range(int(g["reeds"] * self.decor_k)):
            x, z, r = rng.choice(lakes)
            a = rng.uniform(0, math.tau)
            d = r + rng.uniform(-1.0, 2.5)
            px, pz = x + math.cos(a) * d, z + math.sin(a) * d
            y = self.ground_y(px, pz)
            for k in range(3):
                h = rng.uniform(1.2, 2.4)
                mb.add("box", (px + rng.uniform(-0.3, 0.3), y + h / 2, pz + rng.uniform(-0.3, 0.3)), (0.06, h, 0.06),
                       (rng.uniform(-8, 8), 0, rng.uniform(-8, 8)), color="#6b7d3a")
                mb.add("cyl", (px, y + h, pz), (0.12, 0.4, 0.12), color="#5b3a24")
        # деревья
        for i in range(int(g["trees"] * self.decor_k)):
            x, z = self.random_open(self.R * 1.05, 6, r=2.5)
            if self.in_water(x, z):
                continue
            h = rng.uniform(*g["tree_height"])
            self.add_cols(M.deco_tree(mb, x, self.ground_y(x, z) - 0.2, z, h, rng.choice(self.m["palette"]),
                                      "#4a3222", rng))
        # ЛЭП: опоры и провода (на провода можно сесть)
        for li in range(g["power_lines"]):
            a = rng.uniform(0, math.pi) + li * 1.0
            dx, dz = math.cos(a), math.sin(a)
            off = rng.uniform(-self.R * 0.4, self.R * 0.4)
            nx, nz = -dz, dx
            n = g["pylons_per_line"]
            span = self.R * 1.9 / (n - 1)
            prev = None
            yaw = math.degrees(math.atan2(dx, dz)) + 90
            for k in range(n):
                t = -self.R * 0.95 + k * span
                x, z = nx * off + dx * t, nz * off + dz * t
                if math.hypot(x, z) > self.R * 1.0:
                    prev = None
                    continue
                if self.in_water(x, z):
                    x += nx * 18
                    z += nz * 18
                y = self.ground_y(x, z) - 0.3
                cols, attach = M.deco_pylon(mb, x, y, z, g["pylon_height"], yaw)
                self.add_cols(cols)
                if prev is not None:
                    for pa, pb in zip(prev, attach):
                        segs = M.deco_wire(mb, pa, pb, sag=2.8, n=12, thick=0.1)
                        if g.get("wires_perch", True):
                            self.add_wire_segs(segs)
                prev = attach
        # мостки и лодки
        for x, z, r in lakes:
            a = rng.uniform(0, math.tau)
            px, pz = x + math.cos(a) * (r - 2), z + math.sin(a) * (r - 2)
            yaw = -math.degrees(a) + 90
            mb.add("box", (px, -0.3, pz), (2.2, 0.25, 9), (0, yaw, 0), color="#7a5230")
            bx, bz = x + math.cos(a + 1.2) * r * 0.5, z + math.sin(a + 1.2) * r * 0.5
            mb.add("sphere", (bx, -0.8, bz), (1.6, 0.8, 4.2), (0, rng.uniform(0, 180), 0), color="#7c2d12")
            self.free_spots.append((x + math.cos(a) * (r + 6), z + math.sin(a) * (r + 6)))
        for i in range(14):
            self.free_spots.append(self.random_open(self.R * 0.8, 8, r=3))

    # ── Миражск (оригинальный пустынный городок для 5×5) ──────────────────
    def _gen_mirage(self):
        g = self.m["gen"]
        rng = self.rng
        mb, gl = self.mb, self.glow
        pal = self.m["palette"]
        self.zones = g["zones"]
        wh0, wh1 = g["wall_height"]
        Z = {zn["id"]: zn for zn in g["zones"]}

        def rect_of(zid, pad=0.0):
            zn = Z[zid]
            cx, cz = zn["center"]
            w, d = zn["size"]
            return (cx - w / 2 - pad, cz - d / 2 - pad, cx + w / 2 + pad, cz + d / 2 + pad)

        def house(x0, z0, x1, z1, h=None, dome=None):
            w, d = x1 - x0, z1 - z0
            if w < 3 or d < 3:
                return
            h = h or rng.uniform(wh0, wh1 * 0.8)
            col = rng.choice(pal)
            cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
            mb.add("box", (cx, h / 2, cz), (w, h, d), color=col)
            mb.add("box", (cx, h + 0.35, cz), (w + 0.3, 0.7, d + 0.3), color=D.shade(col, -0.12))
            # окна-арки
            for face in range(2):
                nx = int(w // 3.5)
                for i in range(nx):
                    wx = x0 + (i + 0.5) * w / nx
                    zz = z1 + 0.04 if face == 0 else z0 - 0.04
                    mb.add("box", (wx, h * 0.55, zz), (0.9, 1.6, 0.08), color="#3f2d1d")
                    mb.add("cyl8", (wx, h * 0.55 + 0.8, zz), (0.9, 0.08, 0.9), (90, 0, 0), color="#3f2d1d")
            self.add_col(("box", x0, 0, z0, x1, h + 0.7, z1))
            top = h + 0.7
            self.roofs.append((x0 + 0.5, z0 + 0.5, x1 - 0.5, z1 - 0.5, top))
            if dome or (dome is None and rng.random() < 0.18 and min(w, d) > 6):
                r = min(w, d) * 0.36
                mb.add("hemi", (cx, top, cz), (r * 2, r * 1.7, r * 2),
                       color=rng.choice(["#0e7490", "#e7d3ad", "#b45309", "#1d4ed8"]))
                self.add_col(("cyl", cx, cz, r * 0.85, top, top + r * 0.8))
            if rng.random() < 0.3:
                # парапет и коврик на крыше
                mb.add("box", (cx, top + 0.02, cz), (w * 0.5, 0.04, d * 0.4), color=rng.choice(["#b91c1c", "#1e40af", "#a16207"]))

        # пол: плиты площадей
        for zid in ("well", "north", "south"):
            x0, z0, x1, z1 = rect_of(zid)
            mb.add("box", ((x0 + x1) / 2, 0.04, (z0 + z1) / 2), (x1 - x0, 0.08, z1 - z0), color="#e9d8b4")
        # ── площадь колодца
        self.add_cols(M.deco_well(mb, 0, 0))
        for i in range(4):
            a = i / 4 * math.tau + math.pi / 4
            px, pz = math.cos(a) * 10, math.sin(a) * 10
            self.add_cols(M.deco_palm(mb, px, 0, pz, rng.uniform(7, 9), rng))
        # ── дворец визиря
        px0, pz0, px1, pz1 = rect_of("palace")
        hall_x1 = px0 + 13
        mb.add("box", ((px0 + hall_x1) / 2, 7, (pz0 + pz1) / 2), (hall_x1 - px0, 14, pz1 - pz0), color="#efe2c8")
        mb.add("box", ((px0 + hall_x1) / 2, 14.4, (pz0 + pz1) / 2), (hall_x1 - px0 + 0.6, 0.8, pz1 - pz0 + 0.6), color="#c9a66b")
        self.add_col(("box", px0, 0, pz0, hall_x1, 14.8, pz1))
        self.roofs.append((px0 + 1, pz0 + 1, hall_x1 - 1, pz1 - 1, 14.8))
        dcx, dcz = (px0 + hall_x1) / 2, (pz0 + pz1) / 2
        mb.add("cyl12", (dcx, 14.8, dcz), (10, 2.5, 10), color="#e7d3ad")
        mb.add("hemi", (dcx, 17.3, dcz), (10, 9, 10), color="#0e7490")
        mb.add("cone8", (dcx, 21.5, dcz), (0.6, 2.5, 0.6), color="#fbbf24")
        self.add_col(("cyl", dcx, dcz, 5.0, 14.8, 21.5))
        # колоннада двора дворца
        for zz in np.arange(pz0 + 2, pz1, 5):
            mb.add("cyl8", (hall_x1 + 1.5, 0, zz), (1.0, 7, 1.0), color="#d9bf8f")
            self.add_col(("cyl", hall_x1 + 1.5, zz, 0.6, 0, 7))
        mb.add("box", (hall_x1 + 1.5, 7.3, (pz0 + pz1) / 2), (3.2, 0.6, pz1 - pz0), color="#c9a66b")
        self.add_col(("box", hall_x1, 7.0, pz0, hall_x1 + 3.1, 7.6, pz1))
        # фонтан во дворе
        mb.add("cyl12", ((hall_x1 + px1) / 2 + 2, 0, (pz0 + pz1) / 2), (5, 0.8, 5), color="#c9a66b")
        self.water.append(((hall_x1 + px1) / 2 + 2, (pz0 + pz1) / 2, 2.1, 0.7))
        self.add_col(("cyl", (hall_x1 + px1) / 2 + 2, (pz0 + pz1) / 2, 2.5, 0, 0.8))
        # ── крытый базар
        bx0, bz0, bx1, bz1 = rect_of("bazaar")
        roof_y = 7.0
        for xx in (bx0 + 0.6, bx1 - 0.6):
            for zz in np.arange(bz0 + 0.6, bz1, 5.6):
                mb.add("box", (xx, roof_y / 2, zz), (1.0, roof_y, 1.0), color="#c9a66b")
                self.add_col(("box", xx - 0.5, 0, zz - 0.5, xx + 0.5, roof_y, zz + 0.5))
        mb.add("box", ((bx0 + bx1) / 2, roof_y + 0.3, (bz0 + bz1) / 2), (bx1 - bx0 + 1, 0.6, bz1 - bz0 + 1), color="#b8956a")
        for zz in np.arange(bz0 + 3, bz1 - 2, 6):
            mb.add("hemi", ((bx0 + bx1) / 2, roof_y + 0.6, zz), (5, 2.5, 5), color="#e7d3ad")
            self.add_col(("cyl", (bx0 + bx1) / 2, zz, 2.2, roof_y + 0.6, roof_y + 2.6))
        self.add_col(("box", bx0 - 0.5, roof_y, bz0 - 0.5, bx1 + 0.5, roof_y + 0.6, bz1 + 0.5))
        self.roofs.append((bx0 + 1, bz0 + 1, bx1 - 1, bz1 - 1, roof_y + 0.6))
        # прилавки с навесами
        cloth = ["#b91c1c", "#1d4ed8", "#15803d", "#a16207", "#7e22ce", "#0e7490"]
        for i, zz in enumerate(np.arange(bz0 + 4, bz1 - 3, 7)):
            for sx in (-1, 1):
                xx = (bx0 + bx1) / 2 + sx * 6
                mb.add("box", (xx, 0.55, zz), (2.4, 1.1, 4.0), color="#7a5230")
                mb.add("box", (xx, 2.9, zz), (3.0, 0.1, 4.6), (0, 0, -sx * 10), color=cloth[(i * 2 + (sx > 0)) % len(cloth)])
                for k in range(3):
                    mb.add("sphere", (xx, 1.25, zz - 1.2 + k * 1.2), 0.5,
                           color=rng.choice(["#f97316", "#facc15", "#84cc16", "#dc2626"]))
                self.add_col(("box", xx - 1.2, 0, zz - 2.0, xx + 1.2, 1.4, zz + 2.0))
        self.free_spots.append(((bx0 + bx1) / 2, (bz0 + bz1) / 2))
        # ── галерея арок
        gx0, gz0, gx1, gz1 = rect_of("gallery")
        n_arch = g["arches"]
        aw = (gx1 - gx0) / n_arch
        gcz = (gz0 + gz1) / 2
        for i in range(n_arch):
            ax = gx0 + aw * (i + 0.5)
            self.add_cols(M.deco_arch(mb, ax, gz1 - 0.8, aw, 8.0, 1.6, 0, "#e7d3ad"))
        mb.add("box", ((gx0 + gx1) / 2, 8.6, gcz), (gx1 - gx0, 0.6, gz1 - gz0), color="#d9bf8f")
        self.add_col(("box", gx0, 8.3, gz0, gx1, 8.9, gz1))
        mb.add("box", ((gx0 + gx1) / 2, 4.5, gz0 + 0.4), (gx1 - gx0, 9.0, 0.8), color="#c9a66b")
        self.add_col(("box", gx0, 0, gz0, gx1, 9.0, gz0 + 0.8))
        self.roofs.append((gx0 + 1, gz0 + 1, gx1 - 1, gz1 - 1, 8.9))
        # ── лавка телемастера (TV)
        tx0, tz0, tx1, tz1 = rect_of("tvshop")
        th = 6.0
        mb.add("box", ((tx0 + tx1) / 2, th / 2, tz0 + 0.3), (tx1 - tx0, th, 0.6), color="#d9bf8f")
        self.add_col(("box", tx0, 0, tz0, tx1, th, tz0 + 0.6))
        for xx in (tx0 + 0.3, tx1 - 0.3):
            mb.add("box", (xx, th / 2, (tz0 + tz1) / 2), (0.6, th, tz1 - tz0), color="#d9bf8f")
            self.add_col(("box", xx - 0.3, 0, tz0, xx + 0.3, th, tz1))
        mb.add("box", ((tx0 + tx1) / 2, th + 0.3, (tz0 + tz1) / 2), (tx1 - tx0 + 0.6, 0.6, tz1 - tz0 + 0.6), color="#b8956a")
        self.add_col(("box", tx0, th, tz0, tx1, th + 0.6, tz1))
        self.roofs.append((tx0 + 1, tz0 + 1, tx1 - 1, tz1 - 1, th + 0.6))
        # вывеска
        gl.add("box", ((tx0 + tx1) / 2, th + 1.6, tz1 + 0.1), (8, 1.6, 0.2), color="#22d3ee")
        mb.add("box", ((tx0 + tx1) / 2, th + 1.6, tz1), (8.4, 2.0, 0.15), color="#1e293b")
        # декоративные телевизоры на полках (экраны светятся)
        for i in range(g["tvs_decor"]):
            row, colm = divmod(i, 6)
            xx = tx0 + 1.6 + colm * (tx1 - tx0 - 3.2) / 5
            yy = 1.0 + row * 1.6
            mb.add("box", (xx, yy, tz0 + 1.3), (1.3, 1.0, 0.9), color="#334155")
            gl.add("box", (xx, yy + 0.02, tz0 + 1.77), (1.0, 0.72, 0.03),
                   color=rng.choice(["#38bdf8", "#a3e635", "#f472b6", "#e5e7eb", "#facc15"]))
        mb.add("box", ((tx0 + tx1) / 2, 0.45, tz0 + 1.3), (tx1 - tx0 - 1.2, 0.9, 1.2), color="#7a5230")
        mb.add("box", ((tx0 + tx1) / 2, 2.0, tz0 + 1.3), (tx1 - tx0 - 1.2, 0.12, 1.2), color="#7a5230")
        self.free_spots.append(((tx0 + tx1) / 2, (tz0 + tz1) / 2 + 2))
        # ── дворы баз (низкие стены)
        for zid, sgn in (("north", 1), ("south", -1)):
            x0, z0, x1, z1 = rect_of(zid)
            zz = z1 if sgn > 0 else z0
            mb.add("box", ((x0 + x1) / 2, 1.6, zz), (x1 - x0, 3.2, 1.0), color="#c9a66b")
            self.add_col(("box", x0, 0, zz - 0.5, x1, 3.2, zz + 0.5))
            for k in range(3):
                bx = x0 + 6 + k * (x1 - x0 - 12) / 2
                bz = (z0 + z1) / 2 - sgn * 3
                mb.add("box", (bx, 0.9, bz), (3.0, 1.8, 1.4), color="#a16207")
                self.add_col(("box", bx - 1.5, 0, bz - 0.7, bx + 1.5, 1.8, bz + 0.7))
            self.free_spots.append(((x0 + x1) / 2 + 8, (z0 + z1) / 2))
            self.free_spots.append(((x0 + x1) / 2 - 8, (z0 + z1) / 2))
        # ── башни
        towers = [(-30, 40), (30, -40), (54, 28)][:g["towers"]]
        for tx, tz in towers:
            mb.add("cyl8", (tx, 0, tz), (4.4, 20, 4.4), color="#efe2c8")
            mb.add("cyl8", (tx, 20, tz), (5.6, 1.0, 5.6), color="#c9a66b")
            mb.add("hemi", (tx, 21, tz), (4.4, 4.0, 4.4), color="#0e7490")
            mb.add("cone8", (tx, 23, tz), (0.4, 1.8, 0.4), color="#fbbf24")
            self.add_col(("cyl", tx, tz, 2.4, 0, 21))
            self.add_col(("cyl", tx, tz, 2.0, 21, 24.5))
            self.roofs.append((tx - 1.6, tz - 1.6, tx + 1.6, tz + 1.6, 21.0))
        # ── навесы
        for i in range(g["awnings"]):
            x, z = self.random_open(self.R * 0.8, 14, r=2.5)
            M.deco_awning(mb, x, 3.2, z, 4.0, 3.0, rng.choice(cloth), rng.uniform(0, 360))
        # ── жилые кварталы (оставляя три маршрута открытыми)
        keep = [rect_of(z, 4.0) for z in Z]
        keep += [(-7, -80, 7, 80),                       # центральная улица
                 (-58, 22, 10, 30), (-58, -48, -22, -18),  # запад: от двора к дворцу и лавке
                 (10, 34, 56, 52), (22, -58, 56, -22),     # восток: через галерею к базару
                 (-30, -66, 30, -46), (-30, 46, 30, 66)]

        def blocked(x0, z0, x1, z1):
            for a0, b0, a1, b1 in keep:
                if x0 < a1 and x1 > a0 and z0 < b1 and z1 > b0:
                    return True
            if max(math.hypot(x0, z0), math.hypot(x1, z1), math.hypot(x0, z1), math.hypot(x1, z0)) > self.R * 0.88:
                return True
            for tx, tz in towers:
                if x0 - 4 < tx < x1 + 4 and z0 - 4 < tz < z1 + 4:
                    return True
            return False

        cell = 11.0
        for gx in np.arange(-88, 88, cell):
            for gz in np.arange(-88, 88, cell):
                x0, z0 = gx + 1.5, gz + 1.5
                x1, z1 = gx + cell - 1.5, gz + cell - 1.5
                if blocked(x0, z0, x1, z1):
                    continue
                if rng.random() < 0.12:
                    self.free_spots.append(((x0 + x1) / 2, (z0 + z1) / 2))
                    continue
                if rng.random() < 0.35:
                    house(x0, z0, (x0 + x1) / 2 - 0.8, z1)
                    house((x0 + x1) / 2 + 0.8, z0, x1, z1)
                else:
                    house(x0, z0, x1, z1)
        # городская стена
        n = 40
        rr = self.R * 0.97
        for i in range(n):
            a = i / n * math.tau
            x, z = math.cos(a) * rr, math.sin(a) * rr
            seg = 2 * math.pi * rr / n + 0.6
            mb.add("box", (x, 7, z), (seg, 14, 2.5), (0, -math.degrees(a) + 90, 0), color="#c9a66b")
            self.add_col(("cyl", x, z, seg * 0.55, 0, 14))
            if i % 2 == 0:
                mb.add("box", (x, 14.8, z), (1.4, 1.6, 2.6), (0, -math.degrees(a) + 90, 0), color="#b8956a")
        # пальмы у дворов
        for zid in ("north", "south"):
            x0, z0, x1, z1 = rect_of(zid)
            for xx in (x0 + 2, x1 - 2):
                self.add_cols(M.deco_palm(mb, xx, 0, (z0 + z1) / 2, 8, rng))

    # ── Порт Сизый (соревновательная) ─────────────────────────────────────
    def _gen_harbor(self):
        g = self.m["gen"]
        rng = self.rng
        mb, gl = self.mb, self.glow
        pal = self.m["palette"]
        self.zones = [dict(z) for z in g["zones"]]
        Z = {zn["id"]: zn for zn in g["zones"]}
        SX = g["sea_x"]

        def rect_of(zid, pad=0.0):
            zn = Z[zid]
            cx, cz = zn["center"]
            w, d = zn["size"]
            return (cx - w / 2 - pad, cz - d / 2 - pad, cx + w / 2 + pad, cz + d / 2 + pad)

        def box(x0, y0, z0, x1, y1, z1, color, col=True, glow=False):
            (gl if glow else mb).add("box", ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
                                     (x1 - x0, y1 - y0, z1 - z0), color=color)
            if col:
                self.add_col(("box", x0, y0, z0, x1, y1, z1))

        def shed(x0, z0, x1, z1, h, color, stripes=True):
            box(x0, 0, z0, x1, h, z1, color)
            box(x0 - 0.2, h, z0 - 0.2, x1 + 0.2, h + 0.5, z1 + 0.2, D.shade(color, -0.18))
            self.roofs.append((x0 + 0.5, z0 + 0.5, x1 - 0.5, z1 - 0.5, h + 0.5))
            if stripes:
                for k in range(int((x1 - x0) // 1.6)):
                    xx = x0 + 0.8 + k * 1.6
                    for zz in (z0 - 0.05, z1 + 0.05):
                        mb.add("box", (xx, h / 2, zz), (0.12, h - 0.4, 0.08), color=D.shade(color, -0.22))

        def container(x, z, along, length, stack, color=None):
            for k in range(stack):
                c = color or rng.choice(pal)
                self.add_cols(M.deco_container(mb, x, k * 2.6, z, c, along, length))
            sx, sz = (length, 2.5) if along == "x" else (2.5, length)
            top = stack * 2.6
            self.roofs.append((x - sx / 2 + 0.2, z - sz / 2 + 0.2, x + sx / 2 - 0.2, z + sz / 2 - 0.2, top))

        # ── море на востоке: рельеф уходит под воду, у причала — бетонная стенка
        X, Zg = self._grid_xz()
        k = np.clip((X - (SX - 1.0)) / 3.0, 0, 1)
        self.H = self.H * (1 - k) - 5.5 * k
        wy = -1.3
        for zz in np.arange(-self.E, self.E + 1, 12.0):
            self.water.append((SX + 31.0, float(zz), 32.5, wy))
        self.custom_water = True
        wb = M.MeshBuilder()
        wb.add("box", ((SX + self.E) / 2, wy, 0), (self.E - SX + 2, 0.05, 2 * self.E), color=g["water"])
        self.extra_entities.append(M.E(wb.build(), parent=self.root, emissive=0.3, alpha=0.82))
        mb.add("box", (SX - 0.3, -2.5, 0), (0.8, 6.0, 2 * self.R), color="#78716c")
        for zz in np.arange(-self.R * 0.8, self.R * 0.8, 3.0):
            mb.add("box", (SX - 0.3, 0.32, zz), (1.0, 0.18, 2.6), color="#a8a29e")
        # ── разметка: асфальт, жёлтые линии маршрутов
        for zid in ("north", "south", "yard"):
            x0, z0, x1, z1 = rect_of(zid)
            mb.add("box", ((x0 + x1) / 2, 0.03, (z0 + z1) / 2), (x1 - x0, 0.06, z1 - z0), color="#3f3f46")
        for xx in (-8.6, 8.6):
            mb.add("box", (xx, 0.07, 0), (0.25, 0.04, 100), color="#facc15")
        mb.add("box", (37.0, 0.07, 0), (0.25, 0.04, 100), color="#facc15")
        mb.add("box", (-26.5, 0.07, 0), (0.25, 0.04, 70), color="#e5e7eb")

        # ── Склад №7 (запад): длинный ангар с воротами с севера и юга и боковой дверью во двор
        x0, z0, x1, z1 = rect_of("store")
        h, t = 10.0, 0.8
        wall = "#64748b"
        dg = (-44.0, -36.0)
        for zz in (z0, z1 - t):
            box(x0, 0, zz, dg[0], h, zz + t, wall)
            box(dg[1], 0, zz, x1, h, zz + t, wall)
            box(dg[0], 6.0, zz, dg[1], h, zz + t, wall)
            gl.add("box", (sum(dg) / 2, 6.6, zz + (t + 0.06 if zz > 0 else -0.06)), (4.0, 0.9, 0.08),
                   color="#f59e0b")
        box(x0, 0, z0, x0 + t, h, z1, wall)
        box(x1 - t, 0, z0, x1, h, -3.0, wall)
        box(x1 - t, 0, 3.0, x1, h, z1, wall)
        box(x1 - t, 5.0, -3.0, x1, h, 3.0, wall)
        box(x0 - 0.3, h, z0 - 0.3, x1 + 0.3, h + 0.6, z1 + 0.3, "#475569")
        self.roofs.append((x0 + 0.5, z0 + 0.5, x1 - 0.5, z1 - 0.5, h + 0.6))
        for zz in np.arange(z0 + 3, z1 - 2, 5.0):
            mb.add("box", ((x0 + x1) / 2, h + 1.0, zz), (x1 - x0 - 1, 0.8, 0.6), (35, 0, 0), color="#94a3b8")
            gl.add("box", ((x0 + x1) / 2, h - 0.25, zz), (x1 - x0 - 6, 0.12, 0.35), color="#fef3c7")
        for xx in (-47.0, -33.5):
            for (za, zb) in ((-15.0, -3.5), (3.5, 15.0)):
                box(xx - 0.7, 0, za, xx + 0.7, 5.0, zb, "#7c2d12")
                for yy in (1.2, 2.6, 4.0):
                    mb.add("box", (xx, yy, (za + zb) / 2), (1.5, 0.12, zb - za + 0.1), color="#a16207")
                    for q in range(3):
                        mb.add("box", (xx, yy + 0.45, za + 1.6 + q * (zb - za - 3.2) / 2), (1.1, 0.8, 1.1),
                               color=rng.choice(["#d97706", "#78716c", "#1d4ed8", "#15803d"]))
                self.roofs.append((xx - 0.6, za + 0.3, xx + 0.6, zb - 0.3, 5.0))
        # погрузчик посередине
        mb.add("box", (-40.0, 0.9, 0.0), (1.8, 1.2, 3.0), color="#facc15")
        mb.add("box", (-40.0, 2.0, -0.6), (1.6, 0.1, 1.6), color="#1f2937")
        for xx in (-40.6, -39.4):
            mb.add("box", (xx, 1.6, 1.7), (0.15, 3.0, 0.15), color="#1f2937")
        self.add_col(("box", -41.0, 0, -1.6, -39.0, 2.1, 1.9))
        self.free_spots += [(-40.0, -10.0), (-40.0, 10.0), (-40.0, 17.0), (-40.0, -17.0)]
        gl.add("box", (sum(dg) / 2, 8.4, z1 + 0.1), (2.2, 2.2, 0.1), color="#fde68a")

        # ── перегородки между маршрутами: склады-навесы с проходами
        shed(-27.0, 6.0, -18.0, 24.0, 7.0, "#0f766e")
        shed(-27.0, -24.0, -18.0, -6.0, 7.0, "#1d4ed8")
        shed(19.0, 7.0, 30.0, 24.0, 8.0, "#9a3412")
        shed(19.0, -24.0, 30.0, -7.0, 8.0, "#4d7c0f")

        # ── Контейнерный двор (центр): блоки по краям, укрытия посередине, козловой кран
        for cx_ in (-13.75, -11.25, 11.25, 13.75):
            for (za, zb) in ((-21.0, -8.0), (-3.0, 7.0), (12.0, 22.0)):
                outer = abs(cx_) > 12
                st = rng.choice((1, 2, 2, 3)) if outer else rng.choice((1, 1, 2))
                container(cx_, (za + zb) / 2, "z", zb - za, st)
        container(0.0, -12.0, "x", 6.0, 1, "#b91c1c")
        container(-4.5, 4.0, "z", 6.0, 1, "#1d4ed8")
        container(4.5, -2.0, "z", 6.0, 2, "#15803d")
        container(-2.0, 17.0, "x", 6.0, 1, "#c2410c")
        for sx_ in (-1, 1):
            for zz in (12.0, 16.0):
                mb.add("box", (sx_ * 7.2, 5.0, zz), (0.6, 10.0, 0.6), color="#f59e0b")
                self.add_col(("box", sx_ * 7.2 - 0.3, 0, zz - 0.3, sx_ * 7.2 + 0.3, 10.0, zz + 0.3))
        box(-7.8, 10.0, 11.4, 7.8, 11.0, 16.6, "#f59e0b")
        self.roofs.append((-7.4, 11.8, 7.4, 16.2, 11.0))
        mb.add("box", (1.5, 9.0, 14.0), (2.4, 1.6, 2.4), color="#334155")
        self.free_spots += [(0.0, 0.0), (0.0, -18.0), (0.0, 8.0)]

        # ── Контора порта (северо-запад): двухэтажная, окна светятся
        x0, z0, x1, z1 = rect_of("office")
        box(x0, 0, z0, x1, 8.0, z1, "#e7e5e4")
        box(x0 - 0.3, 8.0, z0 - 0.3, x1 + 0.3, 8.6, z1 + 0.3, "#78716c")
        self.roofs.append((x0 + 0.5, z0 + 0.5, x1 - 0.5, z1 - 0.5, 8.6))
        for yy in (2.2, 5.6):
            for k in range(4):
                xx = x0 + 1.8 + k * (x1 - x0 - 3.6) / 3
                for zz in (z0 - 0.06, z1 + 0.06):
                    gl.add("box", (xx, yy, zz), (1.4, 1.2, 0.06),
                           color="#fde68a" if rng.random() < 0.6 else "#334155")
        mb.add("cyl", (x1 - 1.0, 8.6, z1 - 1.0), (0.12, 5.0, 0.12), color="#d4d4d8")
        gl.add("box", (x1 - 0.1, 12.8, z1 - 1.0), (1.8, 1.0, 0.06), color="#38bdf8")

        # ── Рыбный ряд (юго-восток): прилавки под навесами, бочки
        x0, z0, x1, z1 = rect_of("fish")
        cloth = ["#b91c1c", "#1d4ed8", "#0f766e", "#a16207"]
        for i, xx in enumerate(np.arange(x0 + 2.5, x1 - 1, 4.5)):
            for zz, sgn in ((z0 + 2.0, 1), (z1 - 2.0, -1)):
                mb.add("box", (xx, 0.55, zz), (3.4, 1.1, 1.8), color="#7a5230")
                mb.add("box", (xx, 1.15, zz), (3.0, 0.1, 1.5), color="#e0f2fe")
                for q in range(3):
                    mb.add("box", (xx - 1.0 + q, 1.3, zz), (0.8, 0.2, 0.35), (0, rng.uniform(-30, 30), 0),
                           color=rng.choice(["#94a3b8", "#cbd5e1", "#fb7185"]))
                M.deco_awning(mb, xx, 3.0, zz - sgn * 0.3, 3.8, 2.6, cloth[i % len(cloth)], 0.0 if sgn > 0 else 180.0)
                self.add_col(("box", xx - 1.7, 0, zz - 0.9, xx + 1.7, 1.2, zz + 0.9))
        self.free_spots.append(((x0 + x1) / 2, (z0 + z1) / 2))

        # ── Причал (восток): кнехты, два портовых крана, пирс, сухогруз
        for zz in np.arange(-44, 46, 7.0):
            mb.add("cyl8", (SX - 1.6, 0, zz), (0.7, 0.9, 0.7), color="#1f2937")
            self.add_col(("cyl", SX - 1.6, zz, 0.4, 0, 0.9))
        for cz in (20.0, -16.0):
            for lx in (44.0, 55.0):
                for dz in (-4.0, 4.0):
                    mb.add("box", (lx, 9.0, cz + dz), (0.9, 18.0, 0.9), color="#ea580c")
                    self.add_col(("box", lx - 0.45, 0, cz + dz - 0.45, lx + 0.45, 18.0, cz + dz + 0.45))
                mb.add("box", (lx, 3.0, cz), (0.6, 0.6, 8.0), color="#c2410c")
            box(40.0, 18.0, cz - 2.2, 84.0, 19.6, cz + 2.2, "#f97316")
            self.roofs.append((40.4, cz - 1.8, 83.6, cz + 1.8, 19.6))
            box(42.0, 19.6, cz - 2.6, 49.0, 23.0, cz + 2.6, "#e5e7eb")
            self.roofs.append((42.4, cz - 2.2, 48.6, cz + 2.2, 23.0))
            gl.add("box", (62.0, 17.6, cz), (1.2, 0.3, 1.2), color="#fde68a")
            mb.add_segment((66.0, 17.8, cz), (66.0, 6.0, cz), 0.06, "#111827")
            mb.add("box", (66.0, 5.6, cz), (2.4, 0.8, 1.4), color="#1f2937")
        # пирс в море
        box(SX, -0.2, -36.0, 82.0, 0.6, -30.0, "#8b5e34")
        for xx in np.arange(SX + 3, 82, 4.0):
            for zz in (-35.6, -30.4):
                mb.add("cyl8", (xx, -5.0, zz), (0.5, 5.4, 0.5), color="#5c3b1e")
        self.roofs.append((SX + 0.4, -35.6, 81.6, -30.4, 0.6))
        # сухогруз у стенки
        hx0, hx1, hz0, hz1 = 62.0, 74.0, -6.0, 40.0
        box(hx0, -3.0, hz0 + 2.0, hx1, 5.0, hz1, "#1e3a8a")
        mb.add("box", ((hx0 + hx1) / 2, 1.0, hz0 + 1.0), (hx1 - hx0 - 3.0, 8.0, 2.0), color="#1e3a8a")
        self.add_col(("box", hx0 + 1.5, -3.0, hz0, hx1 - 1.5, 5.0, hz0 + 2.0))
        mb.add("box", ((hx0 + hx1) / 2, 5.05, (hz0 + hz1) / 2), (hx1 - hx0 - 0.6, 0.1, hz1 - hz0 - 2.5),
               color="#7f1d1d")
        self.roofs.append((hx0 + 0.5, hz0 + 2.5, hx1 - 0.5, hz1 - 0.5, 5.0))
        box(hx0 + 1.0, 5.0, hz1 - 9.0, hx1 - 1.0, 13.0, hz1 - 1.0, "#f8fafc")
        box(hx0 + 0.6, 13.0, hz1 - 9.4, hx1 - 0.6, 13.6, hz1 - 0.6, "#1f2937")
        self.roofs.append((hx0 + 1.4, hz1 - 8.6, hx1 - 1.4, hz1 - 1.4, 13.6))
        for k in range(5):
            gl.add("box", (hx0 + 2.0 + k * 2.0, 11.0, hz1 - 9.06), (1.4, 1.0, 0.06), color="#fde68a")
        mb.add("cyl8", ((hx0 + hx1) / 2, 13.6, hz1 - 4.0), (1.6, 4.0, 1.6), color="#b91c1c")
        for (cz, st) in ((4.0, 2), (14.0, 1), (22.0, 2)):
            container((hx0 + hx1) / 2 - 2.6, cz, "z", 8.0, st)
            container((hx0 + hx1) / 2 + 0.0, cz, "z", 8.0, 1)
        self.free_spots += [(68.0, 8.0), (48.0, 0.0), (48.0, -30.0), (40.0, 34.0)]
        # маяк на молу
        lx, lz = 66.0, -58.0
        box(lx - 5.0, -2.0, lz - 5.0, lx + 5.0, 0.8, lz + 5.0, "#78716c")
        self.roofs.append((lx - 4.6, lz - 4.6, lx + 4.6, lz + 4.6, 0.8))
        for k in range(6):
            mb.add("cyl8", (lx, 0.8 + k * 3.6, lz), (3.4 - k * 0.22, 3.6, 3.4 - k * 0.22),
                   color="#f8fafc" if k % 2 == 0 else "#dc2626")
        self.add_col(("cyl", lx, lz, 1.8, 0.8, 22.4))
        gl.add("cyl8", (lx, 22.4, lz), (2.0, 2.0, 2.0), color="#fde047")
        mb.add("cone8", (lx, 24.4, lz), (2.6, 2.4, 2.6), color="#1f2937")
        self.roofs.append((lx - 1.2, lz - 1.2, lx + 1.2, lz + 1.2, 24.4))

        # ── северо-восток и юго-запад: штабеля и таможня
        for (cx_, cz_) in ((32.0, 44.0), (38.0, 44.0), (44.0, 40.0)):
            container(cx_, cz_, "z", 8.0, rng.choice((1, 2)))
        shed(-50.0, -54.0, -30.0, -42.0, 9.0, "#57534e")
        shed(-50.0, 42.0, -34.0, 52.0, 6.0, "#7c2d12")
        container(30.0, -50.0, "x", 10.0, 2)
        container(-12.0, -40.0, "x", 8.0, 1)
        container(12.0, 40.0, "x", 8.0, 1)

        # ── ворота баз: низкая стена, ящики-укрытия, столбы в цветах команд
        for zid, sgn, color in (("north", 1, "#3b82f6"), ("south", -1, "#ef4444")):
            x0, z0, x1, z1 = rect_of(zid)
            zz = z1 if sgn > 0 else z0
            box(x0 - 8, 0, zz - 0.5, x1 + 8, 3.2, zz + 0.5, "#57534e")
            for xx in (x0 - 8.0, x1 + 8.0):
                mb.add("box", (xx, 3.0, zz), (1.4, 6.0, 1.4), color="#3f3f46")
                gl.add("box", (xx, 6.2, zz), (1.5, 0.4, 1.5), color=color)
            for kk in range(3):
                bx = x0 + 6 + kk * (x1 - x0 - 12) / 2
                bz = (z0 + z1) / 2 - sgn * 3
                box(bx - 1.5, 0, bz - 0.7, bx + 1.5, 1.8, bz + 0.7, "#a16207")
            self.free_spots += [((x0 + x1) / 2 + 8, (z0 + z1) / 2), ((x0 + x1) / 2 - 8, (z0 + z1) / 2)]

        # ── фонари вдоль маршрутов
        for (x, z, ad) in ((-26.0, 30.0, (1, 0)), (-26.0, -30.0, (1, 0)), (9.5, 30.0, (-1, 0)),
                           (9.5, -30.0, (-1, 0)), (36.0, 30.0, (1, 0)), (36.0, -26.0, (1, 0)),
                           (-9.5, 0.0, (1, 0)), (36.0, 2.0, (1, 0))):
            self.add_cols(M.deco_lamp(mb, gl, x, 0, z, 6.5, "#fed7aa", ad))
        # ── ограда по суше
        rr = self.R * 0.97
        n = 48
        for i in range(n):
            a0, a1 = i / n * math.tau, (i + 1) / n * math.tau
            pa = np.array([math.cos(a0) * rr, 0.0, math.sin(a0) * rr])
            pb = np.array([math.cos(a1) * rr, 0.0, math.sin(a1) * rr])
            if pa[0] < SX - 2 and pb[0] < SX - 2:
                M.deco_fence(mb, pa, pb, 3.2, "#71717a")

    # ═════════════════════════════════════════════════════════════════════
    #  КАРТЫ «ПЛАНА ХОТ-СПОТ»
    # ═════════════════════════════════════════════════════════════════════

    def _team_base(self, team, color):
        """База команды: площадка, П-образная стенка к краю карты, флагшток."""
        mb, gl = self.mb, self.glow
        sx, sz = self.team_anchor(team)
        sgn = 1 if sz > 0 else -1
        self._flatten_disc(sx, sz, 16, 0.0)
        mb.add("box", (sx, 0.08, sz), (26, 0.16, 18), color="#52525b")
        mb.add("box", (sx, 0.17, sz - sgn * 8.6), (26, 0.04, 0.5), color=color)
        back = sz + sgn * 9.5
        mb.add("box", (sx, 1.6, back), (28, 3.2, 1.0), color="#57534e")
        self.add_col(("box", sx - 14, 0, back - 0.5, sx + 14, 3.2, back + 0.5))
        for side in (-1, 1):
            x = sx + side * 14
            mb.add("box", (x, 1.6, sz + sgn * 3), (1.0, 3.2, 13), color="#57534e")
            self.add_col(("box", x - 0.5, 0, sz + sgn * 3 - 6.5, x + 0.5, 3.2, sz + sgn * 3 + 6.5))
        fx, fz = sx + 10, back - sgn * 2
        mb.add("cyl", (fx, 0, fz), (0.25, 12, 0.25), color="#d4d4d8")
        gl.add("box", (fx + 1.6, 10.6, fz), (3.0, 1.8, 0.08), color=color)
        gl.add("box", (sx, 3.25, back - sgn * 0.52), (24, 0.3, 0.06), color=color)
        self.zones.append({"id": "base" + team, "name": f"База: {D.TEAM_NAMES[team]}",
                           "center": (sx, sz), "size": (28, 20)})

    def _point_pad(self, x, z, r, y=0.0, color="#94a3b8"):
        """Площадка точки: бетонный круг и разметка."""
        self.mb.add("disc", (x, y + 0.05, z), (r * 2, 1, r * 2), color=color)
        self.mb.add("disc", (x, y + 0.07, z), (r * 1.6, 1, r * 1.6), color=D.shade(color, -0.12))

    def _perimeter_fence(self, h=2.8, color="#64748b", n=44):
        rr = self.R * 0.97
        for i in range(n):
            a0 = i / n * math.tau
            a1 = (i + 1) / n * math.tau
            pa = np.array([math.cos(a0) * rr, self.ground_y(math.cos(a0) * rr, math.sin(a0) * rr), math.sin(a0) * rr])
            pb = np.array([math.cos(a1) * rr, 0, math.sin(a1) * rr])
            pa[1] = 0
            M.deco_fence(self.mb, pa, pb, h, color)

    def _clear_of(self, x, z, r, keep):
        """Свободно ли место от точек, баз и уже занятых прямоугольников keep."""
        for pt in self.m["gen"].get("points", []):
            px, pz = pt["pos"]
            if math.hypot(x - px, z - pz) < pt["r"] + r + 2:
                return False
        for t in ("A", "B"):
            ax, az = self.team_anchor(t)
            if abs(x - ax) < 16 + r and abs(z - az) < 14 + r:
                return False
        for (kx, kz, kr) in keep:
            if math.hypot(x - kx, z - kz) < kr + r:
                return False
        return math.hypot(x, z) < self.R * 0.9 - r

    # ── Водокачка ─────────────────────────────────────────────────────────
    def _gen_pump(self):
        rng = self.rng
        mb, gl = self.mb, self.glow
        pal = self.m["palette"]
        self._flatten_disc(0, 0, 20, 0.0)
        # водонапорная башня над точкой
        legs = [(5.2, 5.2), (5.2, -5.2), (-5.2, 5.2), (-5.2, -5.2)]
        for lx, lz in legs:
            mb.add("cyl8", (lx, 0, lz), (1.2, 18.5, 1.2), color="#6b7280")
            self.add_col(("cyl", lx, lz, 0.7, 0, 18.5))
        for (ax, az), (bx, bz) in ((legs[0], legs[1]), (legs[1], legs[3]), (legs[3], legs[2]), (legs[2], legs[0])):
            for y0, y1 in ((2.0, 9.0), (9.0, 2.0), (10.0, 17.0), (17.0, 10.0)):
                mb.add_segment((ax, y0, az), (bx, y1, bz), 0.22, "#4b5563")
        mb.add("cyl12", (0, 18.5, 0), (15.0, 7.0, 15.0), color="#b45309")
        for k in range(6):
            mb.add("cyl12", (0, 19.0 + k * 1.1, 0), (15.15, 0.12, 15.15), color="#92400e")
        mb.add("cone8", (0, 25.5, 0), (16.0, 3.4, 16.0), color="#7c2d12")
        mb.add("cyl12", (0, 18.3, 0), (17.5, 0.25, 17.5), color="#3f3f46")
        self.add_col(("cyl", 0, 0, 7.6, 18.1, 25.6))
        self.add_col(("cyl", 0, 0, 3.0, 25.6, 28.8))
        self.roofs.append((-4.5, -4.5, 4.5, 4.5, 25.6))
        gl.add("sphere", (0, 29.0, 0), 0.6, color="#ef4444")
        mb.add("cyl", (0, 0, 0), (1.4, 18.5, 1.4), color="#78716c")
        self.add_col(("cyl", 0, 0, 0.8, 0, 18.5))
        self._point_pad(0, 0, 11, 0.0, "#9ca3af")
        self.zones.append({"id": "tower", "name": "Точка A — Башня", "center": (0, 0), "size": (24, 24)})
        keep = [(0, 0, 14)]
        # насосные станции и цеха по кольцу
        for i, (bx, bz) in enumerate([(-30, 18), (30, -18), (-34, -22), (34, 22)]):
            w, d, h = rng.uniform(12, 16), rng.uniform(9, 12), rng.uniform(6, 9)
            self.add_cols(M.deco_building(mb, gl, bx, bz, w, d, h, rng.choice(pal[:3]), rng, roof="pitched",
                                          lit=0.15))
            keep.append((bx, bz, max(w, d) * 0.7))
            self.roofs.append((bx - w / 2 + 1, bz - d / 2 + 1, bx + w / 2 - 1, bz + d / 2 - 1, h + 0.5))
        self.zones.append({"id": "pumps", "name": "Насосная", "center": (-32, 0), "size": (20, 50)})
        self.zones.append({"id": "shop", "name": "Цех", "center": (32, 0), "size": (20, 50)})
        # трубы по земле — укрытия
        for x0, z0, x1, z1 in [(-24, 18, -8, 6), (8, -6, 24, -18), (-26, -20, -9, -7), (9, 7, 26, 20)]:
            a, b = np.array([x0, 0.9, z0]), np.array([x1, 0.9, z1])
            mb.add_segment(a, b, 1.3, "#475569", prim="cyl")
            n = int(np.linalg.norm(b - a) // 4) + 1
            for k in range(n + 1):
                q = a + (b - a) * (k / n)
                mb.add("box", (q[0], 0.3, q[2]), (0.6, 0.6, 1.8), color="#3f3f46")
                self.add_col(("box", q[0] - 1.0, 0, q[2] - 1.0, q[0] + 1.0, 1.6, q[2] + 1.0))
        # контейнеры и штабеля
        for _ in range(int(14 * max(0.6, self.decor_k))):
            for _t in range(20):
                x, z = rng.uniform(-60, 60), rng.uniform(-48, 48)
                if self._clear_of(x, z, 7, keep):
                    along = rng.choice(["x", "z"])
                    lv = rng.randint(1, 2)
                    for k in range(lv):
                        self.add_cols(M.deco_container(mb, x, k * 2.6, z, rng.choice(pal), along, 8.0))
                    keep.append((x, z, 6))
                    self.roofs.append((x - 1, z - 1, x + 1, z + 1, lv * 2.6))
                    break
        # фонари, деревья по краю
        for i in range(10):
            a = i / 10 * math.tau + 0.3
            x, z = math.cos(a) * 46, math.sin(a) * 46
            if self._clear_of(x, z, 2, keep):
                self.add_cols(M.deco_lamp(mb, gl, x, 0, z, 8.0, "#fef9c3", (-math.cos(a), -math.sin(a))))
        for _ in range(int(26 * self.decor_k)):
            a = rng.uniform(0, math.tau)
            d = rng.uniform(self.R * 0.78, self.R * 0.92)
            x, z = math.cos(a) * d, math.sin(a) * d
            if self._clear_of(x, z, 3, keep):
                self.add_cols(M.deco_tree(mb, x, self.ground_y(x, z), z, rng.uniform(5, 8), "#4d7c0f", rng=rng))
        self._team_base("A", "#3b82f6")
        self._team_base("B", "#ef4444")
        self._perimeter_fence(3.0, "#71717a")
        for _ in range(10):
            self.free_spots.append(self.random_open(self.R * 0.7, 14, r=3))

    # ── Переправа ─────────────────────────────────────────────────────────
    def _gen_crossing(self):
        g = self.m["gen"]
        rng = self.rng
        mb, gl = self.mb, self.glow
        W_, depth = g["river_width"], g["river_depth"]
        X, Z = self._grid_xz()
        bend = 4.0 * np.sin(X / 23.0)
        dz = np.abs(Z - bend)
        k = np.clip(1 - (dz - W_ / 2) / 7.0, 0, 1)
        k = k * k * (3 - 2 * k)
        self.H = self.H * (1 - k) - depth * k
        # вода по руслу (физика — диски, картинка — одна полоса)
        wy = -depth + 1.2
        xs = np.arange(-self.E, self.E + 1, W_ * 0.4)
        for x in xs:
            zc = 4.0 * math.sin(x / 23.0)
            self.water.append((float(x), float(zc), W_ * 0.42, wy))
        self.custom_water = True
        wb = M.MeshBuilder()
        for i in range(len(xs) - 1):
            x0, x1 = xs[i], xs[i + 1]
            z0, z1 = 4.0 * math.sin(x0 / 23.0), 4.0 * math.sin(x1 / 23.0)
            wb.add_segment((x0, wy, z0), (x1, wy, z1), 0.05, g["water"])
            wb.add("box", ((x0 + x1) / 2, wy, (z0 + z1) / 2), (x1 - x0 + 0.6, 0.05, W_ * 0.84),
                   (0, -math.degrees(math.atan2(z1 - z0, x1 - x0)), 0), color=g["water"])
        self.extra_entities.append(M.E(wb.build(), parent=self.root, emissive=0.3, alpha=0.8))
        keep = []
        # каменный мост (точка A)
        bx = -38.0
        zc = 4.0 * math.sin(bx / 23.0)
        L = W_ + 16
        mb.add("box", (bx, 0.6, zc), (8, 0.8, L), color="#a8a29e")
        self.add_col(("box", bx - 4, 0.2, zc - L / 2, bx + 4, 1.0, zc + L / 2))
        for side in (-1, 1):
            mb.add("box", (bx + side * 3.8, 1.55, zc), (0.5, 1.1, L), color="#78716c")
            self.add_col(("box", bx + side * 3.8 - 0.25, 1.0, zc - L / 2, bx + side * 3.8 + 0.25, 2.1, zc + L / 2))
        for pz in (-W_ / 4, W_ / 4):
            mb.add("cyl8", (bx, -depth - 1, zc + pz), (5.0, depth + 1.2, 3.0), color="#78716c")
            self.add_col(("cyl", bx, zc + pz, 2.0, -depth - 1, 0.2))
        self._point_pad(bx, zc, 9, 1.0, "#d6d3d1")
        keep.append((bx, zc, 14))
        # железный мост (точка B)
        bx2 = 38.0
        zc2 = 4.0 * math.sin(bx2 / 23.0)
        mb.add("box", (bx2, 0.6, zc2), (9, 0.6, L), color="#52525b")
        self.add_col(("box", bx2 - 4.5, 0.3, zc2 - L / 2, bx2 + 4.5, 0.9, zc2 + L / 2))
        for side in (-1, 1):
            x = bx2 + side * 4.4
            mb.add("box", (x, 1.3, zc2), (0.35, 0.8, L), color="#7f1d1d")
            self.add_col(("box", x - 0.2, 0.9, zc2 - L / 2, x + 0.2, 1.7, zc2 + L / 2))
            n = 8
            for i in range(n + 1):
                z = zc2 - L / 2 + i * L / n
                mb.add("box", (x, 3.6, z), (0.35, 6.0, 0.35), color="#991b1b")
                if i < n:
                    z2 = z + L / n
                    mb.add_segment((x, 0.9, z), (x, 6.6, z2), 0.25, "#7f1d1d")
            mb.add("box", (x, 6.6, zc2), (0.4, 0.4, L), color="#7f1d1d")
        for i in range(5):
            z = zc2 - L / 2 + i * L / 4
            mb.add("box", (bx2, 6.6, z), (9.2, 0.3, 0.3), color="#7f1d1d")
        for pz in (-W_ / 4, W_ / 4):
            mb.add("cyl8", (bx2, -depth - 1, zc2 + pz), (2.4, depth + 1.4, 2.4), color="#3f3f46")
            self.add_col(("cyl", bx2, zc2 + pz, 1.2, -depth - 1, 0.3))
        self._point_pad(bx2, zc2, 9, 0.9, "#a1a1aa")
        keep.append((bx2, zc2, 14))
        self.zones += [
            {"id": "stone", "name": "Точка A — Каменный мост", "center": (bx, zc), "size": (18, 34)},
            {"id": "iron", "name": "Точка B — Железный мост", "center": (bx2, zc2), "size": (18, 34)},
            {"id": "river", "name": "Русло", "center": (0, 0), "size": (200, W_ + 6)},
        ]
        # деревня на берегах
        for side in (-1, 1):
            for i in range(4):
                for _t in range(16):
                    x = rng.uniform(-70, 70)
                    z = side * rng.uniform(W_ / 2 + 12, 52)
                    if self._clear_of(x, z, 8, keep) and abs(x - bx) > 12 and abs(x - bx2) > 12:
                        w, d, h = rng.uniform(8, 12), rng.uniform(7, 10), rng.uniform(4.5, 7)
                        col = rng.choice(["#e7e5e4", "#fde68a", "#fecaca", "#d6d3d1"])
                        self.add_cols(M.deco_building(mb, gl, x, z, w, d, h, col, rng, base_y=self.ground_y(x, z),
                                                      roof="pitched", lit=0.1))
                        keep.append((x, z, max(w, d) * 0.75))
                        break
        # деревья, камни, ограды
        for _ in range(int(g["trees"] * self.decor_k)):
            for _t in range(10):
                x, z = rng.uniform(-80, 80), rng.uniform(-80, 80)
                if abs(z - 4.0 * math.sin(x / 23.0)) < W_ / 2 + 3:
                    continue
                if self._clear_of(x, z, 3, keep):
                    self.add_cols(M.deco_tree(mb, x, self.ground_y(x, z), z, rng.uniform(5, 9), "#3f6212", rng=rng))
                    keep.append((x, z, 3))
                    break
        for _ in range(int(16 * self.decor_k)):
            x, z = rng.uniform(-70, 70), rng.uniform(-14, 14)
            if self._clear_of(x, z, 2, keep):
                self.add_cols(M.deco_rock(mb, x, self.ground_y(x, z), z, rng.uniform(1.2, 2.6), "#78716c", rng))
        self._team_base("A", "#3b82f6")
        self._team_base("B", "#ef4444")
        self._perimeter_fence(2.4, "#78716c")
        for _ in range(10):
            self.free_spots.append(self.random_open(self.R * 0.75, 20, r=3))

    # ── Теплотрасса ───────────────────────────────────────────────────────
    def _gen_heatline(self):
        rng = self.rng
        mb, gl = self.mb, self.glow
        pal = self.m["palette"]
        pts = {p["id"]: p["pos"] for p in self.m["gen"]["points"]}
        for p in pts.values():
            self._flatten_disc(p[0], p[1], 14, 0.0)
        keep = [(p[0], p[1], 12) for p in pts.values()]

        def pipe(a, b, r=0.75, y=1.4):
            a, b = np.array([a[0], y, a[1]]), np.array([b[0], y, b[1]])
            mb.add_segment(a, b, r * 2, "#cbd5e1", prim="cyl")
            mb.add_segment(a + (0, -r * 0.2, 0), b + (0, -r * 0.2, 0), r * 2.05, "#94a3b8", prim="cyl")
            L = float(np.linalg.norm(b - a))
            n = int(L // 5) + 1
            for k in range(n + 1):
                q = a + (b - a) * (k / n)
                mb.add("box", (q[0], (y - r) / 2, q[2]), (0.5, y - r, 0.5), color="#57534e")
            x0, x1 = min(a[0], b[0]) - r, max(a[0], b[0]) + r
            z0, z1 = min(a[2], b[2]) - r, max(a[2], b[2]) + r
            self.add_col(("box", x0, 0, z0, x1, y + r, z1))

        # две нитки труб с востока на запад и П-образные «ворота»
        for zz in (13.0, 16.0):
            pipe((-88, zz), (32, zz))
            pipe((60, zz), (88, zz))
        for zz in (-13.0, -16.0):
            pipe((-88, zz), (-60, zz))
            pipe((-32, zz), (88, zz))
        # ворота трубы над точкой C (север) и у котельной (юг)
        for gx, zz in ((46, 14.5), (-46, -14.5)):
            for dx in (-14, 14):
                mb.add("cyl8", (gx + dx, 0, zz), (1.6, 7.8, 1.6), color="#cbd5e1")
                self.add_col(("cyl", gx + dx, zz, 0.9, 0, 7.8))
            mb.add_segment((gx - 14, 7.4, zz), (gx + 14, 7.4, zz), 1.6, "#cbd5e1", prim="cyl")
            self.add_col(("box", gx - 14, 6.6, zz - 0.8, gx + 14, 8.2, zz + 0.8))
            self.roofs.append((gx - 12, zz - 0.6, gx + 12, zz + 0.6, 8.2))
        # точка A: котельная с трубой
        ax, az = pts["A"]
        self.add_cols(M.deco_building(mb, gl, ax - 8, az + 18, 22, 12, 10, "#9a3412", rng, roof="flat", lit=0.3))
        keep.append((ax - 8, az + 18, 14))
        self.roofs.append((ax - 18, az + 13, ax + 2, az + 23, 10.5))
        cx, cz = ax + 8, az + 20
        for k in range(8):
            mb.add("cyl8", (cx, k * 5.0, cz), (3.2 - k * 0.15, 5.0, 3.2 - k * 0.15),
                   color="#dc2626" if k % 2 == 0 else "#f8fafc")
        self.add_col(("cyl", cx, cz, 1.6, 0, 40))
        gl.add("sphere", (cx, 40.5, cz), 0.5, color="#ef4444")
        self._point_pad(ax, az, 9, 0.0, "#94a3b8")
        # точка B: гаражи
        bx, bz = pts["B"]
        for row in (-1, 1):
            z = bz + row * 8
            for i in range(-4, 5):
                if i == 0:
                    continue
                x = bx + i * 4.2
                col = rng.choice(["#64748b", "#475569", "#7c2d12", "#0f766e", "#6b7280"])
                mb.add("box", (x, 1.5, z), (4.0, 3.0, 6.0), color=col)
                mb.add("box", (x, 1.25, z - row * 3.02), (3.0, 2.4, 0.06), color=D.shade(col, -0.25))
                mb.add("box", (x, 3.08, z), (4.1, 0.16, 6.2), color="#f1f5f9")
            self.add_col(("box", bx - 4.2 * 4 - 2, 0, z - 3, bx - 2.2, 3.1, z + 3))
            self.add_col(("box", bx + 2.2, 0, z - 3, bx + 4.2 * 4 + 2, 3.1, z + 3))
            self.roofs.append((bx - 18, z - 2.6, bx - 3, z + 2.6, 3.1))
            self.roofs.append((bx + 3, z - 2.6, bx + 18, z + 2.6, 3.1))
        self._point_pad(bx, bz, 9, 0.0, "#94a3b8")
        # точка C: под воротами трубы
        self._point_pad(pts["C"][0], pts["C"][1], 9, 0.0, "#94a3b8")
        self.zones += [
            {"id": "boiler", "name": "Точка A — Котельная", "center": pts["A"], "size": (26, 26)},
            {"id": "garages", "name": "Точка B — Гаражи", "center": pts["B"], "size": (40, 28)},
            {"id": "gate", "name": "Точка C — Ворота трубы", "center": pts["C"], "size": (30, 24)},
        ]
        # панельки по краю
        for i in range(int(10 * max(0.6, self.decor_k))):
            for _t in range(16):
                a = rng.uniform(0, math.tau)
                d = rng.uniform(self.R * 0.62, self.R * 0.8)
                x, z = math.cos(a) * d, math.sin(a) * d
                if self._clear_of(x, z, 12, keep) and abs(z) > 24:
                    h = rng.choice([15.5, 18.7, 27.5])
                    w, dd = rng.choice([(30, 12), (12, 30), (24, 12)])
                    self.add_cols(M.deco_building(mb, gl, x, z, w, dd, h, rng.choice(pal[:3]), rng, roof="flat",
                                                  lit=0.35, window_col="#fde68a"))
                    keep.append((x, z, max(w, dd) * 0.7))
                    self.roofs.append((x - w / 2 + 1, z - dd / 2 + 1, x + w / 2 - 1, z + dd / 2 - 1, h + 0.5))
                    break
        # сугробы и ёлки
        for _ in range(int(40 * self.decor_k)):
            x, z = rng.uniform(-85, 85), rng.uniform(-85, 85)
            if self._clear_of(x, z, 2.5, keep):
                s_ = rng.uniform(1.5, 3.5)
                mb.add("hemi", (x, -0.2, z), (s_ * 2, s_ * 0.6, s_ * 1.6), color="#f8fafc")
        for _ in range(int(36 * self.decor_k)):
            for _t in range(8):
                a = rng.uniform(0, math.tau)
                d = rng.uniform(self.R * 0.45, self.R * 0.92)
                x, z = math.cos(a) * d, math.sin(a) * d
                if self._clear_of(x, z, 3, keep):
                    self.add_cols(M.deco_pine(mb, x, self.ground_y(x, z), z, rng.uniform(7, 12), "#14532d"))
                    mb.add("cone", (x, self.ground_y(x, z) + 6.0, z), (2.2, 1.6, 2.2), color="#f8fafc")
                    keep.append((x, z, 3))
                    break
        # фонари вдоль труб
        for i in range(12):
            x = -80 + i * 14.5
            z = 20.0 if i % 2 == 0 else -20.0
            if self._clear_of(x, z, 1.5, keep):
                self.add_cols(M.deco_lamp(mb, gl, x, 0, z, 7.0, "#fde68a", (0, -1 if z > 0 else 1)))
        self._team_base("A", "#3b82f6")
        self._team_base("B", "#ef4444")
        self._perimeter_fence(2.6, "#94a3b8", 52)
        for _ in range(12):
            self.free_spots.append(self.random_open(self.R * 0.75, 18, r=3))
