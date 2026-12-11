# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.10 — ai.py
Мозг бота: выбор цели (без «двое на одного»), бегство из зоны, лечение
(способностями и аптечками), отступление, применение способностей по
дистанции, облёт препятствий, лут ящиков, борьба с застреванием,
захват и защита точек «Хот-Спота», игра от базы в раундах.
"""

import math
import random

from ursina import Vec3

import data as D
import abilities as A
from entities import yaw_of, pitch_of, angle_diff, flat_dir

RANGED_KINDS = ("projectile", "chain", "beam", "meteor")


class BotBrain:
    def __init__(self, battle, bird, difficulty="normal"):
        self.battle = battle
        self.bird = bird
        self.d = D.DIFFICULTIES[difficulty]
        self.think_t = random.uniform(0.0, 0.5)
        self.mode = "wander"
        self.goal = None
        self.target = None
        self.err_yaw = 0.0
        self.err_pitch = 0.0
        self.strafe = 0.0
        self.strafe_t = 0.0
        self.climb_t = 0.0
        self.stuck_t = 0.0
        self.last_pos = Vec3(bird.pos)
        self.block_t = 0.0
        self.phase = "attack"
        self.phase_t = 0.0
        self.wander_t = 0.0
        self.boss = bird.boss
        self.pref = self._pref_range()

    def _pref_range(self):
        b = self.bird
        best = 2.4
        for i, ab in enumerate(b.abilities):
            if not D.slot_unlocked(i, b.stars):
                continue
            a = D.ABILITIES[ab]
            if a["kind"] in RANGED_KINDS and a["kind"] != "meteor":
                best = max(best, min(18.0, D.ability_range(ab) * 0.55))
        if b.cls == "marksman":
            best = max(best, 14.0)
        if b.cls in ("killer", "fighter", "tank"):
            best = min(best, 6.0) if best > 2.4 else best
        return best

    # ── решение (раз в reaction секунд) ──────────────────────────────────
    def think(self):
        b = self.bird
        bt = self.battle
        w = bt.world
        hpf = b.hp / b.max_hp
        zone = bt.zone
        self.err_yaw = random.uniform(-1, 1) * self.d["aim_error"]
        self.err_pitch = random.uniform(-1, 1) * self.d["aim_error"] * 0.5

        # 1) зона
        if zone is not None and zone.active:
            dz = math.hypot(b.pos.x - zone.cx, b.pos.z - zone.cz)
            limit = zone.radius - D.ZONE["edge_warn"] * 0.6
            target_r = max(zone.target_radius, 0.0)
            if dz > limit or dz > target_r + 2 and zone.shrinking and dz > zone.radius - 15:
                k = min(1.0, max(0.0, (target_r * 0.5) / max(dz, 1e-3)))
                gx = zone.cx + (b.pos.x - zone.cx) * k
                gz = zone.cz + (b.pos.z - zone.cz) * k
                self.mode = "zone"
                self.goal = Vec3(gx, w.surface_y(gx, gz) + 8, gz)
                self._abilities_while_moving()
                return

        # 2) выбор цели
        self._pick_target()
        t = self.target

        # 3) лечение / отступление
        if hpf < self.d["heal_at"]:
            if self._try_heal():
                pass
            elif t is not None and hpf < self.d["retreat_at"] and (t.pos - b.pos).length() < 25:
                self.mode = "flee"
                away = (b.pos - t.pos)
                away.y = 0
                if away.length() < 0.1:
                    away = flat_dir(random.uniform(0, 360))
                p = b.pos + away.normalized() * 30
                if zone is not None and zone.active:
                    p = Vec3(p.x * 0.6 + zone.cx * 0.4, p.y, p.z * 0.6 + zone.cz * 0.4)
                self.goal = Vec3(p.x, w.surface_y(p.x, p.z) + 10, p.z)
                kit = self._nearest_pickup("medkit", 60)
                if kit is not None:
                    self.goal = kit.pos
                    self.mode = "heal"
                self._use_escape()
                return
        # союзники-лекари лечат команду
        self._support_allies()

        # Хот-Спот: точка важнее погони за дальней целью
        hs = getattr(bt, "hotspot", None)
        if hs is not None:
            pt = hs.objective_for(b)
            if pt is not None:
                d_pt = math.hypot(b.pos.x - pt["x"], b.pos.z - pt["z"])
                near_t = t is not None and (t.pos - b.pos).length() < (18 if d_pt < pt["r"] + 4 else 12)
                if not near_t:
                    self.mode = "objective"
                    a = random.uniform(0, math.tau)
                    rr = random.uniform(0, pt["r"] * 0.6)
                    gx, gz = pt["x"] + math.cos(a) * rr, pt["z"] + math.sin(a) * rr
                    hover = 1.2 if (b.flies and d_pt < pt["r"]) else (6.0 if b.flies else 0.5)
                    self.goal = Vec3(gx, pt["y"] + hover, gz)
                    if t is not None and (t.pos - b.pos).length() < 25:
                        self._abilities_while_moving()
                    return

        if t is not None:
            self.mode = "fight"
            self._fight_abilities(t)
            return
        # 4) без цели: лут и прогулка
        self.mode = "wander"
        if self.goal is None or (self.goal - b.pos).length() < 6 or self.wander_t <= 0:
            self.wander_t = random.uniform(5, 9)
            br = self._nearest_breakable(70)
            if br is not None and random.random() < 0.6:
                self.goal = br.center()
                self.mode = "loot"
            else:
                pk = self._nearest_pickup(None, 60)
                if pk is not None and random.random() < 0.5:
                    self.goal = pk.pos
                else:
                    cx, cz = (zone.cx, zone.cz) if (zone is not None and zone.active) else (0.0, 0.0)
                    rr = zone.radius * 0.6 if (zone is not None and zone.active) else w.R * 0.6
                    a = random.uniform(0, math.tau)
                    x, z = cx + math.cos(a) * random.uniform(0, rr), cz + math.sin(a) * random.uniform(0, rr)
                    self.goal = Vec3(x, w.surface_y(x, z) + random.uniform(6, 16), z)
        if self.goal is not None and self.mode == "loot":
            if (self.goal - b.center()).length() < 3.0:
                if b.slot_ready(0):
                    b.intent.yaw = yaw_of(self.goal - b.center())
                    b.intent.pitch = pitch_of(self.goal - b.center())
                    A.use_slot(bt, b, 0)

    def _pick_target(self):
        b = self.bird
        bt = self.battle
        cands = bt.enemies_of(b)
        if not cands:
            self.target = None
            b.target = None
            return
        if bt.mode == "waves" and not b.team:
            self.target = cands[0]
            b.target = self.target
            return
        best, bs = None, 1e9
        for e in cands:
            dist = (e.pos - b.pos).length()
            if dist > 140:
                continue
            attackers = bt.attackers_of(e, exclude=b)
            score = dist + attackers * 45.0
            if e.hp / e.max_hp < 0.35:
                score -= 12.0
            if e is self.target:
                score -= 15.0
            if e.last_attacker is b:
                score -= 10.0
            if b.last_attacker is e and bt.time - b.last_hit_t < 4.0:
                score -= 25.0
            if score < bs:
                best, bs = e, score
        self.target = best
        b.target = best

    def _nearest_pickup(self, kind, maxd):
        b = self.bird
        best, bd = None, maxd
        for p in self.battle.world.pickups:
            if not p.alive or (kind and p.kind != kind):
                continue
            d = (p.pos - b.pos).length()
            if d < bd:
                best, bd = p, d
        return best

    def _nearest_breakable(self, maxd):
        b = self.bird
        best, bd = None, maxd
        for br in self.battle.world.breakables:
            if not br.alive:
                continue
            d = (br.pos - b.pos).length()
            if d < bd:
                best, bd = br, d
        return best

    def _try_heal(self):
        b = self.bird
        bt = self.battle
        if b.cls == "healer" and A.skill_ready(b):
            A.use_skill(bt, b)
            return True
        for i, ab in enumerate(b.abilities):
            if D.ABILITIES[ab]["kind"] == "heal" and b.slot_ready(i):
                A.use_slot(bt, b, i)
                return True
        for i, ab in enumerate(b.abilities):
            if ab == "ward" and b.slot_ready(i):
                A.use_slot(bt, b, i)
                return True
        if b.cls == "tank":
            self.block_t = 1.5
        return False

    def _support_allies(self):
        b = self.bird
        bt = self.battle
        if not bt.teams:
            return
        low = [a for a in bt.allies_of(b, include_self=False) if a.hp / a.max_hp < 0.5 and
               (a.pos - b.pos).length() < 12]
        if not low:
            return
        if b.cls == "healer" and A.skill_ready(b):
            A.use_skill(bt, b)
            return
        for i, ab in enumerate(b.abilities):
            if D.ABILITIES[ab]["kind"] == "heal" and b.slot_ready(i) and random.random() < 0.7:
                A.use_slot(bt, b, i)
                return

    def _use_escape(self):
        b = self.bird
        bt = self.battle
        if random.random() > self.d["ability_chance"]:
            return
        if b.slot_ready(1) and D.ABILITIES[b.abilities[1]]["kind"] == "dash":
            away = self.goal - b.pos
            b.intent.yaw = yaw_of(away)
            b.intent.pitch = 10
            b.yaw = b.intent.yaw
            A.use_slot(bt, b, 1)
        elif b.cls in ("killer", "mage") and A.skill_ready(b):
            away = self.goal - b.pos
            b.intent.yaw = yaw_of(away)
            b.yaw = b.intent.yaw
            A.use_skill(bt, b)

    def _abilities_while_moving(self):
        b = self.bird
        if self.target is not None and self.target.alive:
            d = (self.target.pos - b.pos).length()
            if d < 8 and b.slot_ready(0):
                self._aim_at(self.target)
                A.use_slot(self.battle, b, 0)

    def _aim_at(self, t):
        b = self.bird
        to = t.center() - b.eye()
        # упреждение для снарядов
        lead = t.vel * min(0.6, to.length() / 35.0)
        to = to + lead
        b.intent.yaw = yaw_of(to) + self.err_yaw
        b.intent.pitch = D.clamp(pitch_of(to) + self.err_pitch, -70, 70)

    def _fight_abilities(self, t):
        b = self.bird
        bt = self.battle
        dist = (t.center() - b.center()).length()
        facing = abs(angle_diff(b.yaw, yaw_of(t.center() - b.center()))) < 35
        chance = self.d["ability_chance"]
        visible = bt.world.line_clear(b.eye(), t.center(), 1.5)
        hpf = b.hp / b.max_hp
        # навык класса
        sk = b.cls_skill
        if b.cls == "tank":
            if dist < 7 and (hpf < 0.7 or t.cls in ("killer", "fighter")) and random.random() < chance:
                self.block_t = random.uniform(0.8, 1.8)
        elif A.skill_ready(b) and random.random() < chance * 0.7:
            sid = sk["id"]
            if sid in ("rage", "focus") and dist < (8 if sid == "rage" else 30) and visible:
                A.use_skill(bt, b)
            elif sid == "heal" and hpf < 0.75:
                A.use_skill(bt, b)
            elif sid in ("shadow_dash", "arcane_shift") and 3.5 < dist < sk["dist"] + 3 and visible:
                self._aim_at(t)
                b.yaw = b.intent.yaw
                A.use_skill(bt, b)
        # слоты: перебор от сильных к слабым
        order = [5, 4, 3, 2, 1, 0]
        used = False
        for i in order:
            if not b.slot_ready(i):
                continue
            ab = b.abilities[i]
            a = D.ABILITIES[ab]
            kind = a["kind"]
            rng = D.ability_range(ab)
            if i == 0:
                if dist <= rng + t.hit_r + 0.6 and visible:
                    self._aim_at(t)
                    if facing or not b.flies:
                        A.use_slot(bt, b, 0)
                        used = True
                continue
            if random.random() > chance:
                continue
            if kind == "heal":
                if hpf < 0.6 or (bt.teams and any(x.hp / x.max_hp < 0.5 for x in bt.allies_of(b))):
                    A.use_slot(bt, b, i)
                    used = True
                    break
                continue
            if kind == "buff":
                if dist < 12 and hpf < 0.85:
                    A.use_slot(bt, b, i)
                    used = True
                    break
                continue
            if kind == "dash":
                if 6 < dist < 22 and visible and facing:
                    self._aim_at(t)
                    A.use_slot(bt, b, i)
                    used = True
                    break
                continue
            if kind in ("aoe", "radial"):
                if dist <= max(rng, 4.0) and visible:
                    self._aim_at(t)
                    A.use_slot(bt, b, i)
                    used = True
                    break
                continue
            if dist <= rng and visible:
                self._aim_at(t)
                if kind in ("projectile", "chain", "beam", "cone", "lunge", "dive", "teleport") and not facing \
                        and b.flies:
                    continue
                A.use_slot(bt, b, i)
                used = True
                break
        return used

    # ── каждый кадр: управление ──────────────────────────────────────────
    def update(self, dt):
        b = self.bird
        if not b.alive:
            return
        bt = self.battle
        w = bt.world
        it = b.intent
        self.think_t -= dt
        self.wander_t -= dt
        if self.think_t <= 0:
            self.think_t = self.d["reaction"] * random.uniform(0.6, 1.25)
            self.think()
        it.block = self.block_t > 0
        if self.block_t > 0:
            self.block_t -= dt

        # куда лететь
        goal = None
        aim_target = None
        t = self.target if (self.target is not None and self.target.alive) else None
        if self.mode == "fight" and t is not None:
            to = t.center() - b.center()
            dist = to.length()
            aim_target = t
            self.phase_t -= dt
            if self.pref > 6:
                # стрелки держат дистанцию: заход на цель / отход
                if self.phase == "attack" and dist < self.pref * 0.55:
                    self.phase = "reposition"
                    self.phase_t = random.uniform(1.2, 2.0)
                elif self.phase == "reposition" and self.phase_t <= 0:
                    self.phase = "attack"
                if self.phase == "reposition":
                    side = flat_dir(yaw_of(to) + 120 * (1 if self.strafe >= 0 else -1))
                    goal = b.pos + side * 20 + Vec3(0, 3, 0)
                    aim_target = None
                else:
                    goal = t.center() + Vec3(0, 2.0, 0)
            else:
                goal = t.center()
            self.strafe_t -= dt
            if self.strafe_t <= 0:
                self.strafe_t = random.uniform(0.6, 1.6)
                self.strafe = random.choice([-1, -0.6, 0, 0.6, 1])
        elif self.goal is not None:
            goal = self.goal
        if goal is None:
            goal = b.pos + flat_dir(b.yaw) * 10

        to = goal - b.center()
        dist = to.length()
        yaw = yaw_of(to)
        pitch = pitch_of(to)
        if aim_target is not None and dist < 30:
            tt = aim_target.center() - b.eye()
            yaw = yaw_of(tt) + self.err_yaw * 0.3
            pitch = pitch_of(tt) + self.err_pitch * 0.3

        if b.flies:
            # высота над поверхностью и облёт препятствий
            ground = w.surface_y(b.pos.x, b.pos.z, below=b.pos.y + 1.0)
            alt = b.pos.y - ground
            ahead = b.center() + flat_dir(b.yaw) * 6.0
            if w.point_blocked(ahead.x, ahead.y, ahead.z) or w.point_blocked(ahead.x, ahead.y - 1.5, ahead.z):
                self.climb_t = 0.9
            if self.climb_t > 0:
                self.climb_t -= dt
                pitch = max(pitch, 45.0)
            if alt < 3.0 and pitch < 10 and not (aim_target is not None and dist < 5):
                pitch = max(pitch, 18.0)
            if b.pos.y > w.ceiling - 4:
                pitch = min(pitch, -8.0)
            it.fwd = 1.0
            if self.mode == "fight" and aim_target is not None:
                if dist < 3.0:
                    it.fwd = 0.6
                it.strafe = self.strafe * (0.7 if dist < 15 else 0.2)
            else:
                it.strafe = 0.0
            if b.state in ("ground", "perch"):
                it.up = True
            else:
                it.up = False
            it.down = False
            if self.mode == "objective" and self.goal is not None:
                # сесть на точку и держать её
                gd = math.hypot(b.pos.x - self.goal.x, b.pos.z - self.goal.z)
                if gd < 8.0:
                    it.up = False
                    it.down = b.state == "fly"
                    it.fwd = 0.0 if gd < 1.5 else 0.45
        else:
            # наземные: бег, прыжки
            ahead = b.pos + flat_dir(b.yaw) * 1.5 + Vec3(0, 0.6, 0)
            blocked = w.point_blocked(ahead.x, ahead.y, ahead.z)
            it.up = blocked and b.on_ground
            it.fwd = 1.0 if dist > 1.6 else 0.0
            it.strafe = self.strafe * 0.5 if self.mode == "fight" else 0.0
            it.down = False

        # застревание
        self.stuck_t += dt
        if self.stuck_t > 1.0:
            moved = (b.pos - self.last_pos).length()
            if moved < 1.2 and it.fwd > 0.5 and b.forced is None:
                self.climb_t = 1.2
                self.strafe = random.choice([-1, 1])
                self.strafe_t = 1.0
                if not b.flies and b.on_ground:
                    it.up = True
                yaw += random.uniform(-100, 100)
            self.last_pos = Vec3(b.pos)
            self.stuck_t = 0.0

        it.yaw = yaw
        it.pitch = D.clamp(pitch, -60, 65)
        # спринт: догнать, убежать, успеть в зону
        far = dist > 28 and self.mode in ("fight", "zone")
        it.sprint = (far or self.mode in ("flee", "zone")) and b.stamina > 35
