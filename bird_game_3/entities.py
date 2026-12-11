# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.10 — entities.py
Птица в бою: лётная физика со сваливанием, бег/посадка/провода, стамина и
спринт, статусы и стихии, урон/щиты/блок, возрождение, табличка с именем.
Снаряды: болты, перья, сферы, метеоры — с самонаведением и пробитием.
"""

import math
import random

from ursina import Entity, Vec3, Color, Text, destroy, camera

import data as D
import models as M

FL = D.FLIGHT
ST = D.STAMINA


def look_dir(yaw, pitch):
    y, p = math.radians(yaw), math.radians(pitch)
    return Vec3(math.sin(y) * math.cos(p), math.sin(p), math.cos(y) * math.cos(p))


def flat_dir(yaw):
    y = math.radians(yaw)
    return Vec3(math.sin(y), 0, math.cos(y))


def yaw_of(v):
    return math.degrees(math.atan2(v.x, v.z))


def pitch_of(v):
    h = math.hypot(v.x, v.z)
    return math.degrees(math.atan2(v.y, max(h, 1e-6)))


def angle_diff(a, b):
    return (b - a + 180.0) % 360.0 - 180.0


def approach(cur, tgt, rate):
    if cur < tgt:
        return min(tgt, cur + rate)
    return max(tgt, cur - rate)


class Intent:
    __slots__ = ("fwd", "strafe", "up", "down", "sprint", "yaw", "pitch", "block")

    def __init__(self):
        self.fwd = 0.0
        self.strafe = 0.0
        self.up = False
        self.down = False
        self.sprint = False
        self.yaw = 0.0
        self.pitch = 0.0
        self.block = False


# ═══════════════════════════════════════════════════════════════════════════
#  ПТИЦА
# ═══════════════════════════════════════════════════════════════════════════

class Bird:
    def __init__(self, battle, bird_id, level=1, stars=1, evolved=False, skin=0, name="", team=None,
                 is_player=False, hp_mul=1.0, dmg_mul=1.0, size_mul=1.0, boss=False, pos=(0, 10, 0), yaw=0.0):
        self.battle = battle
        self.id = bird_id
        self.b = D.get_bird(bird_id)
        self.level, self.stars, self.evolved, self.skin = level, stars, evolved, skin
        self.name = name or D.bird_display_name(bird_id, evolved)
        self.display = D.bird_display_name(bird_id, evolved)
        self.team = team
        self.is_player = is_player
        self.boss = boss
        self.cls = self.b["cls"]
        self.cls_skill = D.CLASSES[self.cls]["skill"]
        self.mods = D.bird_mods(bird_id, evolved)
        st = D.compute_stats(bird_id, level, stars, evolved)
        self.max_hp = st["hp"] * hp_mul
        self.hp = self.max_hp
        self.dmg = st["dmg"] * dmg_mul
        self.spd = st["spd"]
        self.power = st["power"]
        self.native_ground = not D.can_fly(bird_id, evolved)
        self.flies = (not self.native_ground) and not getattr(battle, "no_flight", False)
        self.element = self.b.get("dot")
        self.size = self.b.get("size", 1.0) * size_mul
        self.r = 0.55 * self.size
        self.hit_r = 0.95 * self.size
        self.abilities = list(self.b["abil"])
        self.ab_names = [self.b["abs"][k] for k in D.SLOT_KEYS]
        self.cds = [0.0] * 6
        self.cd_max = [D.ability_cooldown(a, self.mods) for a in self.abilities]
        self.skill_cd = 0.0
        self.alive = True
        self.pos = Vec3(*pos)
        self.vel = Vec3(0, 0, 0)
        self.knock = Vec3(0, 0, 0)
        self.yaw = yaw
        self.body_yaw = yaw
        self.pitch = 0.0
        self.roll = 0.0
        self.state = "fly" if self.flies else "ground"
        self.stamina = ST["max"]
        self.stam_delay = 0.0
        self.sprinting = False
        self.status = {}
        self.shield = 0.0
        self.shield_t = 0.0
        self.blocking = False
        self.revive_used = False
        self.forced = None
        self.intent = Intent()
        self.intent.yaw = yaw
        self.kills = 0
        self.damage_dealt = 0.0
        self.deaths = 0
        self.last_attacker = None
        self.last_hit_t = -99.0
        self.dot_acc = 0.0
        self.dot_tick = 0.0
        self.regen_acc = 0.0
        self.death_t = 0.0
        self.place = 0
        self.picked_feathers = 0
        self.spawn_iframe(D.COMBAT["iframes_on_spawn"])
        self.brain = None
        self.target = None
        self.flap_t = 0.0
        self.air_t = 0.0
        self.anim_mode = "fly"
        self.spectating = False
        self.wind_k = 0.0
        # модель
        self.model = M.BirdModel(bird_id, skin, evolved, parent=battle.root,
                                 particles=battle.quality["bird_fx"])
        self.model.scale = 1.15 * self.size
        self.model.fx_sink = getattr(battle, "fx", None)
        self._lod_acc = 0.0
        self._hidden_far = False
        self.model.position = self.pos
        self.model.rotation_y = yaw
        self.plate = None
        if not is_player:
            self._make_plate()

    # ── табличка ─────────────────────────────────────────────────────────
    def _make_plate(self):
        h = self.model.height * self.model.scale_y + 0.6
        self.plate = Entity(parent=self.battle.root, billboard=True)
        self.plate_h = h
        c = D.UI["enemy"]
        if self.battle.teams and self.team == self.battle.player_team:
            c = D.UI["ally"]
        if self.boss:
            c = D.UI["amber"]
        self.plate_name = Text(M.T(self.name), parent=self.plate, origin=(0, 0), y=0.36, scale=9,
                               color=M.col(c))
        self.plate_bg = Entity(parent=self.plate, model="quad", scale=(1.6, 0.14), color=M.col("#000000", 0.6),
                               z=0.01)
        self.plate_fill = Entity(parent=self.plate, model="quad", origin=(-0.5, 0), x=-0.78, scale=(1.56, 0.1),
                                 color=M.col(c))
        self.plate_shield = Entity(parent=self.plate, model="quad", origin=(-0.5, 0), x=-0.78, y=0.11,
                                   scale=(1e-4, 0.05), color=M.col(D.UI["shield"]))
        for e in (self.plate_bg, self.plate_fill, self.plate_shield):
            e.setDepthWrite(False)
        if self.boss:
            self.plate.scale = 1.6

    def _update_plate(self, cam_pos):
        if self.plate is None:
            return
        if not self.alive:
            self.plate.enabled = False
            return
        d = (self.pos - cam_pos).length()
        show = d < self.battle.quality["plate_dist"] or self.boss
        if show and not self.battle.can_see(self):
            show = False
        self.plate.enabled = show
        if not show:
            return
        self.plate.position = self.pos + Vec3(0, self.plate_h, 0)
        k = max(0.0, self.hp / self.max_hp)
        self.plate_fill.scale_x = max(1e-4, 1.56 * k)
        sk = min(1.0, self.shield / self.max_hp)
        self.plate_shield.scale_x = max(1e-4, 1.56 * sk)
        self.plate_shield.visible = sk > 0.001
        s = max(0.6, d / 24.0) * (1.6 if self.boss else 1.0)
        self.plate.scale = s

    # ── статусы ──────────────────────────────────────────────────────────
    def has(self, name):
        return name in self.status

    def status_names(self):
        out = list(self.status.keys())
        if self.blocking:
            out.append("block")
        if self.shield > 0:
            out.append("shield")
        if self.sprinting:
            out.append("sprint")
        return out

    def add_status(self, name, dur, **kw):
        s = self.status.get(name)
        if s is None:
            s = {"t": 0.0}
            self.status[name] = s
        s["t"] = max(s["t"], dur)
        s.update(kw)
        return s

    def spawn_iframe(self, t):
        self.add_status("iframe", t)

    def apply_element(self, element, src=None, src_dmg=10.0, extend=0.0):
        if not element or not self.alive:
            return
        e = D.ELEMENTS[element]
        dps = D.element_dps(element, src_dmg)
        s = self.add_status(element, e["dur"] + extend, dps=dps, src=src)
        s["dps"] = max(s.get("dps", 0), dps)
        if element == "frost":
            self.add_status("slow", e["dur"] + extend, amount=e["slow"])

    def cleanse(self):
        for k in ("burn", "poison", "frost", "slow", "daze", "mark"):
            self.status.pop(k, None)

    def add_shield(self, amount, dur):
        self.shield = max(self.shield, amount)
        self.shield_t = max(self.shield_t, dur)

    def speed_mul(self):
        m = self.mods["spd_mul"]
        s = self.status.get("slow")
        if s:
            m *= 1.0 - s.get("amount", 0.4)
        if self.blocking:
            m *= 1.0 - self.cls_skill.get("slow", 0.6)
        if "sprint" in self.status:
            m *= self.status["sprint"].get("amount", 1.35)
        return m

    # ── урон и лечение ───────────────────────────────────────────────────
    def heal(self, amount, src=None, show=True):
        if not self.alive or amount <= 0:
            return 0.0
        before = self.hp
        self.hp = min(self.max_hp, self.hp + amount)
        got = self.hp - before
        if got > 0.5 and show:
            self.battle.on_heal(src or self, self, got)
        return got

    def take_damage(self, amount, src=None, kind="hit", show=True, crit=False):
        if not self.alive or amount <= 0:
            return 0.0
        if "iframe" in self.status:
            if show:
                self.battle.on_immune(self)
            return 0.0
        v = D.incoming_damage(amount, self.mods, self.status, tank_block=self.blocking)
        if self.shield > 0:
            ab = min(self.shield, v)
            self.shield -= ab
            v -= ab
            if ab > 0 and show:
                self.battle.on_shield_hit(self, ab)
        self.hp -= v
        if src is not None and src is not self:
            self.last_attacker = src
            self.last_hit_t = self.battle.time
        if v > 0:
            self.model.flash(0.1)
        self.battle.on_damage(src, self, v, kind, show, crit)
        if self.hp <= 0:
            if self.mods["revive"] > 0 and not self.revive_used:
                self.revive_used = True
                self.hp = self.max_hp * self.mods["revive"]
                self.cleanse()
                self.spawn_iframe(1.5)
                self.battle.on_revive(self)
            else:
                self.die(src)
        return v

    def deal(self, target, base, ab_type=None, element=None, knock_dir=None, knock=0.0, proj=False,
             kind="hit", show=True, daze=0.0):
        """Нанести урон цели от этой птицы."""
        if target is None or not target.alive or target is self:
            return 0.0
        v = base
        if proj and "focus" in self.status:
            v *= 1.0 + self.cls_skill.get("dmg_bonus", 0.4)
        marked = "mark" in target.status
        v = D.outgoing_damage(v, self.mods, self.status, target.hp / target.max_hp, marked)
        crit = random.random() < 0.08
        if crit:
            v *= 1.5
        dealt = target.take_damage(v, self, kind, show, crit)
        self.damage_dealt += dealt
        if dealt > 0 or target.alive:
            if element:
                target.apply_element(element, self, self.dmg)
            if knock and knock_dir is not None:
                target.push(knock_dir, knock)
            if daze:
                target.add_status("daze", daze)
        return dealt

    def push(self, direction, strength):
        d = Vec3(direction.x, direction.y, direction.z)
        if d.length() < 1e-4:
            return
        d = d.normalized()
        d.y = max(d.y, 0.25)
        k = strength * self.mods["knock_taken_mul"] * (0.6 if self.boss else 1.0)
        if self.blocking:
            k *= 0.4
        self.knock += d.normalized() * k
        if self.state in ("ground", "perch") and self.flies:
            self.state = "fly"

    def die(self, killer=None):
        if not self.alive:
            return
        self.alive = False
        self.hp = 0
        self.deaths += 1
        self.status.clear()
        self.shield = 0
        self.blocking = False
        self.forced = None
        self.death_t = 0.0
        self.state = "dead"
        self.vel = Vec3(self.vel.x * 0.3, 4.0, self.vel.z * 0.3)
        self.battle.on_kill(killer if killer is not None else self.last_attacker, self)

    # ── применение способностей ──────────────────────────────────────────
    def slot_ready(self, i):
        return self.alive and D.slot_unlocked(i, self.stars) and self.cds[i] <= 0 and self.forced is None

    def aim_dir(self):
        yaw, pitch = self.intent.yaw, self.intent.pitch
        if "daze" in self.status:
            yaw += random.uniform(-D.DAZE_AIM_JITTER, D.DAZE_AIM_JITTER)
            pitch += random.uniform(-D.DAZE_AIM_JITTER, D.DAZE_AIM_JITTER) * 0.5
        return look_dir(yaw, pitch)

    def center(self):
        return self.pos + Vec3(0, self.r + 0.15 * self.size, 0)

    def eye(self):
        return self.pos + Vec3(0, self.model.height * self.model.scale_y * 0.75, 0)

    # ── кадр ─────────────────────────────────────────────────────────────
    def update(self, dt):
        if not self.alive:
            self._update_dead(dt)
            return
        self._update_status(dt)
        for i in range(6):
            if self.cds[i] > 0:
                self.cds[i] = max(0.0, self.cds[i] - dt)
        if self.skill_cd > 0:
            self.skill_cd = max(0.0, self.skill_cd - dt)
        self._update_block()
        self._update_stamina(dt)
        p0 = Vec3(self.pos)     # копия: pos меняется на месте (+=)
        if self.forced is not None:
            self._update_forced(dt)
        else:
            self._physics(dt)
        self._sweep(p0)
        self._collide(dt)
        self._update_model(dt)

    def _update_status(self, dt):
        dead = []
        dot = 0.0
        dot_src = None
        for name, s in self.status.items():
            s["t"] -= dt
            if name in ("burn", "poison", "frost"):
                dot += s.get("dps", 0.0)
                dot_src = s.get("src") or dot_src
            if s["t"] <= 0:
                dead.append(name)
        for n in dead:
            self.status.pop(n, None)
        if dot > 0:
            self.dot_acc += dot * dt
            self.dot_tick += dt
            if self.dot_tick >= 0.5:
                self.dot_tick = 0.0
                amt = self.dot_acc
                self.dot_acc = 0.0
                if amt > 0:
                    v = self.take_damage(amt, dot_src, "dot")
                    if dot_src is not None and dot_src is not self:
                        dot_src.damage_dealt += v
        else:
            self.dot_acc = 0.0
            self.dot_tick = 0.0
        if self.shield_t > 0:
            self.shield_t -= dt
            if self.shield_t <= 0:
                self.shield = 0.0
        regen = self.mods["regen"]
        if "regen" in self.status:
            regen += self.status["regen"].get("hps", 0.0)
        if regen > 0 and self.hp < self.max_hp:
            self.regen_acc += regen * dt
            if self.regen_acc >= 1.0:
                self.heal(self.regen_acc, show=False)
                self.regen_acc = 0.0

    def _update_block(self):
        self.blocking = bool(self.cls == "tank" and self.intent.block and self.alive)

    def _update_stamina(self, dt):
        moving = self.intent.fwd > 0.1 or abs(self.intent.strafe) > 0.1
        want = self.intent.sprint and moving and not self.blocking
        if want and self.stamina > (0 if self.sprinting else ST["min_to_sprint"]):
            self.sprinting = True
            self.stamina = max(0.0, self.stamina - ST["drain"] * dt)
            self.stam_delay = ST["regen_delay"]
            if self.stamina <= 0:
                self.sprinting = False
        else:
            self.sprinting = False
            if self.stam_delay > 0:
                self.stam_delay -= dt
            else:
                self.stamina = min(ST["max"], self.stamina + ST["regen"] * dt)

    def _base_speed(self):
        v = self.spd * self.speed_mul()
        if self.sprinting:
            v *= ST["sprint_mul"]
        return v

    def _physics(self, dt):
        it = self.intent
        g = FL["gravity"]
        # поворот: игрок — мгновенно к камере, боты — с ограничением
        if self.is_player:
            self.yaw = it.yaw
            self.pitch = it.pitch
        else:
            rate = FL["turn_rate"] * 1.4 * dt
            self.yaw += D.clamp(angle_diff(self.yaw, it.yaw), -rate, rate)
            self.pitch = approach(self.pitch, it.pitch, rate)
        self.pitch = D.clamp(self.pitch, -FL["pitch_limit"], FL["pitch_limit"])
        speed = self._base_speed()
        if self.state == "fly":
            fwd = look_dir(self.yaw, self.pitch)
            right = flat_dir(self.yaw + 90)
            thr = it.fwd if it.fwd > 0.05 else (FL["min_cruise"] if it.fwd > -0.05 else 0.0)
            desired = fwd * (speed * thr) + right * (it.strafe * speed * 0.55)
            if it.up:
                desired.y += FL["climb_rate"]
            if it.down:
                desired.y -= FL["descend_rate"]
            k = min(1.0, dt * 2.6)
            self.vel.x += (desired.x - self.vel.x) * k
            self.vel.z += (desired.z - self.vel.z) * k
            hs = math.hypot(self.vel.x, self.vel.z)
            stall_k = D.clamp(1.0 - hs / FL["stall_speed"], 0.0, 1.0) if not self.b["id"] == "hummingbird" else \
                D.clamp(1.0 - hs / FL["stall_speed"], 0.0, 1.0) * 0.5
            self.vel.y += (desired.y - self.vel.y) * k * (1.0 - stall_k)
            if stall_k > 0:
                self.vel.y -= g * FL["stall_gravity_mul"] * stall_k * dt
            if "poison" in self.status:
                self.vel.y -= g * (1.0 - D.ELEMENTS["poison"]["lift_mul"]) * 0.35 * dt
            self.stall = stall_k > 0.35
            self.vel.y = max(self.vel.y, -45.0)
        else:
            # бег по земле / сидим на проводе
            fwd = flat_dir(self.yaw)
            right = flat_dir(self.yaw + 90)
            gm = FL["ground_speed_mul"] if self.flies else 0.85
            desired = fwd * (it.fwd * speed * gm) + right * (it.strafe * speed * gm * 0.8)
            k = min(1.0, dt * 9.0)
            self.vel.x += (desired.x - self.vel.x) * k
            self.vel.z += (desired.z - self.vel.z) * k
            self.vel.y -= g * dt
            self.stall = False
            if it.up:
                if self.flies:
                    self.state = "fly"
                    self.vel.y = FL["takeoff_speed"]
                    self.battle.sfx_at("flap", self.pos, 0.7)
                elif self.on_ground:
                    self.vel.y = FL["ground_jump"]
                    self.on_ground = False
            elif self.state == "perch" and (it.fwd > 0.3 or abs(it.strafe) > 0.3):
                self.state = "fly"
                self.vel.y = 3.0
        # отбрасывание
        if self.knock.length() > 0.05:
            self.knock *= max(0.0, 1.0 - D.COMBAT["knock_decay"] * dt)
        else:
            self.knock = Vec3(0, 0, 0)
        self.pos += (self.vel + self.knock) * dt

    on_ground = False
    stall = False

    def _update_forced(self, dt):
        f = self.forced
        f["t"] -= dt
        self.pos += f["vel"] * dt
        self.vel = f["vel"] * 0.4
        if f.get("tick"):
            f["tick"](self, dt)
        if f["t"] <= 0:
            self.forced = None
            end = f.get("on_end")
            if end:
                end(self)

    def _sweep(self, p0):
        """Пошаговое движение p0 → pos: быстрые рывки/пике/телепорт-рывки не
        проскакивают сквозь тонкие стены (раньше коллизия проверялась только в
        конечной точке кадра)."""
        w = self.battle.world
        r = self.r
        dx, dy, dz = self.pos.x - p0.x, self.pos.y - p0.y, self.pos.z - p0.z
        L = math.sqrt(dx * dx + dy * dy + dz * dz)
        step = max(0.3, r * 0.9)
        if L <= step:
            return
        n = min(48, int(math.ceil(L / step)))
        sx, sy, sz = dx / n, dy / n, dz / n
        x, y, z = p0.x, p0.y, p0.z
        hit_wall = False
        for _ in range(n):
            x, y, z = w.clamp_bounds(x + sx, y + sy, z + sz)
            fy = w.floor_y(x, z)
            if y < fy:
                y = fy
            cx, cy, cz, _sup, wall = w.collide(x, y + r, z, r)
            x, y, z = cx, cy - r, cz
            if wall is not None:
                nx, nz = wall
                d = sx * nx + sz * nz
                if d < 0:              # убираем составляющую «в стену» у оставшегося пути
                    sx -= nx * d
                    sz -= nz * d
                hit_wall = True
                if self.forced is not None and self.forced.get("stop_on_wall"):
                    break
        if hit_wall and self.forced is not None and self.forced.get("stop_on_wall"):
            self.forced["t"] = 0.0
        self.pos = Vec3(x, y, z)

    def _collide(self, dt):
        w = self.battle.world
        r = self.r
        x, y, z = w.clamp_bounds(self.pos.x, self.pos.y, self.pos.z)
        cx, cy, cz, support, wall = w.collide(x, y + r, z, r)
        y = cy - r
        x, z = cx, cz
        if w.point_blocked(x, y + r, z):
            # застряли внутри геометрии (зажало между коллайдерами) — ищем ближайшее свободное место
            x, y, z = w.free_spot(x, y, z, r)
        if wall is not None:
            nx, nz = wall
            dv = self.vel.x * nx + self.vel.z * nz
            if dv < 0:
                self.vel.x -= nx * dv
                self.vel.z -= nz * dv
            if self.forced is not None and self.forced.get("stop_on_wall"):
                self.forced["t"] = 0.0
        floor = w.floor_y(x, z)
        sup = floor
        if support is not None and support > sup - 0.01:
            sup = support
        grounded = y <= sup + 0.04
        if grounded:
            y = sup
        # провода ЛЭП — можно сесть
        if self.state == "fly" and self.vel.y <= 0.5 and self.forced is None:
            wy = w.wire_support(x, y, z)
            hs = math.hypot(self.vel.x, self.vel.z)
            if wy is not None and (self.intent.down or hs < FL["landing_speed"] * 2.2):
                y = wy
                self.state = "perch"
                self.vel = Vec3(0, 0, 0)
                self.battle.on_land(self, "perch")
        if self.state == "perch":
            wy = w.wire_support(x, y + 0.1, z, 0.8)
            if wy is None:
                self.state = "fly"
            else:
                y = wy
                self.vel.y = 0
                self.vel.x *= 0.5
                self.vel.z *= 0.5
        self.on_ground = grounded
        if grounded:
            if self.state == "fly":
                hs = math.hypot(self.vel.x, self.vel.z)
                if self.vel.y <= 0 and (self.intent.down or hs < FL["landing_speed"] * 1.6 or self.stall):
                    self.state = "ground"
                    self.battle.on_land(self, "ground")
                if self.vel.y < 0:
                    self.vel.y = 0
            elif self.state == "ground":
                if self.vel.y < 0:
                    self.vel.y = 0
        else:
            if self.state == "ground" and self.flies and y > sup + 0.6:
                self.state = "fly"
        if y > w.ceiling and self.vel.y > 0:
            self.vel.y = 0
        self.pos = Vec3(x, y, z)

    def _update_model(self, dt):
        m = self.model
        m.position = self.pos
        if not self.is_player:
            # LOD: дальние птицы анимируются реже, совсем дальние не рисуются
            cp = self.battle.cam_pos
            dx, dy, dz = self.pos.x - cp.x, self.pos.y - cp.y, self.pos.z - cp.z
            d2 = dx * dx + dy * dy + dz * dz
            q = self.battle.quality
            vd = q["view_dist"]
            hide = d2 > vd * vd and not self.boss
            if hide != self._hidden_far:
                self._hidden_far = hide
                m.visible = not hide
            if hide:
                m.rotation_y = self.body_yaw
                return
            lod = q["bots_lod"]
            if d2 > lod * lod:
                self._lod_acc += dt
                if self._lod_acc < 0.1:
                    return
                dt = self._lod_acc
            self._lod_acc = 0.0
        hs = math.hypot(self.vel.x, self.vel.z)
        if self.state == "fly":
            if hs > 1.0:
                target_yaw = yaw_of(self.vel)
            else:
                target_yaw = self.yaw
            if self.is_player or hs < 3:
                target_yaw = self.yaw
            dy = angle_diff(self.body_yaw, target_yaw)
            self.body_yaw += dy * min(1.0, dt * 9)
            self.roll += (D.clamp(dy * 1.2 + self.intent.strafe * -18, -40, 40) - self.roll) * min(1.0, dt * 5)
            body_pitch = pitch_of(self.vel) if hs > 2 or abs(self.vel.y) > 2 else self.pitch * 0.5
            mode = "stall" if self.stall else "fly"
            if self.forced is not None and self.forced.get("pose") == "dive":
                body_pitch = -50
        else:
            dy = angle_diff(self.body_yaw, self.yaw)
            self.body_yaw += dy * min(1.0, dt * 12)
            self.roll *= max(0.0, 1 - dt * 8)
            body_pitch = 0.0
            mode = "ground"
        m.rotation_y = self.body_yaw
        sn = D.clamp(hs / max(self.spd, 1.0), 0.0, 1.6)
        m.animate(dt, mode, sn, body_pitch, self.roll, hs > 0.6)
        # тонировка статусов
        if "frost" in self.status:
            m.set_tint(0.75, 0.9, 1.25)
        elif "poison" in self.status:
            m.set_tint(0.85, 1.15, 0.75)
        elif "burn" in self.status:
            m.set_tint(1.25, 0.85, 0.7)
        elif "iframe" in self.status and int(self.battle.time * 12) % 2 == 0:
            m.set_tint(1.4, 1.4, 1.4)
        elif self.blocking:
            m.set_tint(0.8, 0.95, 1.25)
        elif "rage" in self.status:
            m.set_tint(1.3, 0.8, 0.7)
        elif m.tint != (1.0, 1.0, 1.0):
            m.set_tint(1.0)
        if self.state == "fly" and self.wind_k > 0:
            pass

    def _update_dead(self, dt):
        self.death_t += dt
        w = self.battle.world
        if self.death_t < 3.0:
            self.vel.y -= FL["gravity"] * dt
            self.pos += self.vel * dt
            fy = w.surface_y(self.pos.x, self.pos.z, below=self.pos.y + 0.5)
            if self.pos.y < fy:
                self.pos = Vec3(self.pos.x, fy, self.pos.z)
                self.vel = Vec3(0, 0, 0)
            self.model.position = self.pos
            self.model.animate(dt, "dead", 0, 0, 0, False)
            k = max(0.0, 1.0 - self.death_t / 3.0)
            self.model.set_tint(0.45 + 0.55 * k)
        elif self.model.visible:
            self.model.set_visible(False)
        if self.plate is not None:
            self.plate.enabled = False

    def respawn(self, pos):
        self.alive = True
        self.hp = self.max_hp
        self.pos = Vec3(*pos)
        self.vel = Vec3(0, 0, 0)
        self.state = "fly" if self.flies else "ground"
        self.status.clear()
        self.spawn_iframe(D.COMBAT["iframes_on_spawn"])
        self.model.set_visible(True)
        self.model.set_tint(1.0)

    def destroy(self):
        destroy(self.model)
        if self.plate is not None:
            destroy(self.plate)


# ═══════════════════════════════════════════════════════════════════════════
#  СНАРЯДЫ
# ═══════════════════════════════════════════════════════════════════════════

PROJ_LOOK = {
    "bolt":    {"mesh": "cone8", "scale": (0.28, 1.3, 0.28), "rot": (90, 0, 0), "trail": 0.09},
    "feather": {"mesh": "feather", "scale": (0.7, 0.7, 1.2), "rot": (0, 0, 0), "trail": 0.06},
    "orb":     {"mesh": "sphere_hi", "scale": 0.7, "rot": (0, 0, 0), "trail": 0.16},
    "meteor":  {"mesh": "sphere", "scale": 1.6, "rot": (0, 0, 0), "trail": 0.5},
}


class Projectile:
    __slots__ = ("owner", "pos", "vel", "dmg", "radius", "life", "homing", "pierce", "element", "kind",
                 "color", "e", "hit", "ab", "knock", "t", "target", "on_hit", "gravity", "explode")


class ProjectileManager:
    def __init__(self, battle):
        self.battle = battle
        self.items = []
        self.pool = {}

    def _get(self, kind, color):
        look = PROJ_LOOK[kind]
        lst = self.pool.get(kind)
        if lst:
            e = lst.pop()
            e.enabled = True
        else:
            e = M.E(M.shared_mesh(look["mesh"]), parent=self.battle.root, emissive=0.85)
            inner = Entity(parent=e)
            e.inner = inner
        e.scale = look["scale"]
        e.color = M.col(color)
        return e

    def spawn(self, owner, pos, direction, speed, dmg, radius=0.5, life=1.5, homing=0.0, pierce=False,
              element=None, kind="feather", color="#ffffff", ab=None, knock=0.0, target=None, on_hit=None,
              gravity=0.0, explode=0.0):
        p = Projectile()
        p.owner = owner
        p.pos = Vec3(*pos)
        d = Vec3(*direction)
        p.vel = (d.normalized() if d.length() > 1e-5 else Vec3(0, 0, 1)) * speed
        p.dmg = dmg
        p.radius = radius
        p.life = life
        p.homing = homing
        p.pierce = pierce
        p.element = element
        p.kind = kind
        p.color = color
        p.ab = ab
        p.knock = knock
        p.t = 0.0
        p.hit = set()
        p.target = target
        p.on_hit = on_hit
        p.gravity = gravity
        p.explode = explode
        p.e = self._get(kind, color)
        p.e.position = p.pos
        p.e.look_at(p.pos + p.vel)
        self.items.append(p)
        return p

    def _release(self, p):
        p.e.enabled = False
        self.pool.setdefault(p.kind, []).append(p.e)

    def update(self, dt):
        b = self.battle
        w = b.world
        fx = b.fx
        alive = []
        for p in self.items:
            p.t += dt
            p.life -= dt
            if p.life <= 0 or not p.e:
                self._finish(p, None)
                continue
            # самонаведение
            if p.homing > 0 and p.owner is not None:
                tgt = p.target if (p.target is not None and p.target.alive) else None
                if tgt is None:
                    best, bd = None, 30.0
                    sp = p.vel.length()
                    vd = p.vel / max(sp, 1e-5)
                    for o in b.enemies_of(p.owner):
                        to = o.center() - p.pos
                        dist = to.length()
                        if dist < bd and dist > 0.1 and (to / dist).dot(vd) > 0.55:
                            best, bd = o, dist
                    tgt = best
                    p.target = tgt
                if tgt is not None:
                    sp = p.vel.length()
                    want = (tgt.center() - p.pos).normalized() * sp
                    k = min(1.0, p.homing * dt)
                    p.vel = (p.vel + (want - p.vel) * k).normalized() * sp
            if p.gravity:
                p.vel.y -= p.gravity * dt
            step = p.vel * dt
            p.pos += step
            p.e.position = p.pos
            if p.kind != "orb" and p.kind != "meteor":
                p.e.look_at(p.pos + p.vel)
            else:
                p.e.rotation_y += 400 * dt
            if random.random() < b.quality["particles"]:
                fx.trail(p.pos, p.color, PROJ_LOOK[p.kind]["trail"] * (2.2 if p.kind == "meteor" else 1.0),
                         0.25 if p.kind != "meteor" else 0.5)
            # мир
            if w.point_blocked(p.pos.x, p.pos.y, p.pos.z) or p.pos.y > w.ceiling + 30:
                self._finish(p, None)
                continue
            # птицы
            done = False
            for o in b.enemies_of(p.owner):
                if o in p.hit:
                    continue
                if (o.center() - p.pos).length() < p.radius + o.hit_r:
                    p.hit.add(o)
                    if p.explode <= 0:
                        p.owner.deal(o, p.dmg, p.ab, p.element, p.vel.normalized(), p.knock, proj=True)
                        fx.burst(p.pos, p.color, 6, 5, 0.35, 0.18)
                        b.sfx_at("hit", p.pos, 0.6)
                        if p.on_hit:
                            p.on_hit(p, o)
                    if not p.pierce:
                        self._finish(p, o)
                        done = True
                        break
            if done:
                continue
            # ящики
            for br in w.breakables:
                if br.alive and (br.center() - p.pos).length() < p.radius + br.radius:
                    b.hit_breakable(br, p.dmg, p.owner)
                    if not p.pierce:
                        self._finish(p, None)
                        done = True
                    break
            if done:
                continue
            alive.append(p)
        self.items = alive

    def _finish(self, p, hit_bird):
        b = self.battle
        if p.explode > 0:
            b.explode(p.owner, p.pos, p.explode, p.dmg, p.color, element=p.element, ab=p.ab, knock=p.knock)
        elif hit_bird is None and p.life > 0:
            b.fx.burst(p.pos, p.color, 5, 3, 0.3, 0.14)
        self._release(p)

    def clear(self):
        for p in self.items:
            self._release(p)
        self.items = []
