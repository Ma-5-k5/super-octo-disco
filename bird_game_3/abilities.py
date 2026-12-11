# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.10 — abilities.py
Реализация всех 33 типов способностей (по kind из data.ABILITIES) и шести
навыков классов. Таймеры — через battle.schedule().
"""

import math
import random

from ursina import Vec3

import data as D
from entities import look_dir, flat_dir, yaw_of


# ═══════════════════════════════════════════════════════════════════════════
#  ВСПОМОГАТЕЛЬНОЕ
# ═══════════════════════════════════════════════════════════════════════════

def _elem(bird, ab):
    e = ab.get("element")
    if e == "bird":
        return bird.element
    return e


def _dmg(bird, ab_type):
    return D.ability_damage(ab_type, bird.dmg, bird.mods)


def _rad(bird, ab_type, key="radius"):
    return D.ability_radius(ab_type, bird.mods, key)


def enemies_in_radius(battle, bird, center, radius):
    out = []
    for e in battle.enemies_of(bird):
        if (e.center() - center).length() <= radius + e.hit_r * 0.6:
            out.append(e)
    return out


def enemies_in_cone(battle, bird, origin, direction, rng, arc, need_los=True):
    out = []
    d = direction.normalized()
    half = math.radians(arc / 2.0)
    for e in battle.enemies_of(bird):
        to = e.center() - origin
        dist = to.length()
        if dist > rng + e.hit_r:
            continue
        if dist > 0.6:
            cosang = D.clamp(to.normalized().dot(d), -1.0, 1.0)
            ang = math.acos(cosang)
            # близкие цели прощают больший угол
            slack = math.atan2(e.hit_r, max(dist, 0.5))
            if ang > half + slack:
                continue
        if need_los and not battle.world.line_clear(origin, e.center(), 1.0):
            continue
        out.append((dist, e))
    out.sort(key=lambda t: t[0])
    return [e for _, e in out]


def aim_point(battle, bird, rng):
    """Точка прицела: враг у луча прицела или поверхность по лучу."""
    o = bird.eye()
    d = bird.aim_dir()
    if bird.target is not None and bird.target.alive and not bird.is_player:
        p = bird.target.pos
        if (p - o).length() <= rng * 1.1:
            return Vec3(p.x, p.y, p.z)
    best, bd = None, 1e9
    for e in battle.enemies_of(bird):
        to = e.center() - o
        dist = to.length()
        if dist > rng or dist < 0.5:
            continue
        if to.normalized().dot(d) > 0.965 and dist < bd:
            best, bd = e, dist
    if best is not None:
        return Vec3(best.pos.x, best.pos.y, best.pos.z)
    hit = battle.world.ray_hit(o, o + d * rng, 1.0)
    p = o + d * (rng * (hit if hit is not None else 1.0))
    y = battle.world.surface_y(p.x, p.z, below=p.y + 0.5)
    if hit is None and p.y - y > 6:
        y = p.y - 1.0 if bird.state == "fly" else y
    return Vec3(p.x, max(y, battle.world.floor_y(p.x, p.z)), p.z)


def teleport_target(battle, bird, dist, direction=None):
    d = direction if direction is not None else bird.aim_dir()
    if bird.state != "fly":
        d = Vec3(d.x, max(d.y, 0.0), d.z)
    if d.length() < 1e-4:
        d = flat_dir(bird.yaw)
    d = d.normalized()
    w = battle.world
    c = bird.center()
    best = Vec3(c.x, c.y, c.z)
    steps = int(dist / 0.5)
    r = bird.r
    for i in range(1, steps + 1):
        p = c + d * (i * 0.5)
        ahead = p + d * r          # смотрим на радиус вперёд — не «влипаем» в стену
        if (w.point_blocked(p.x, p.y, p.z) or w.point_blocked(p.x, p.y + r, p.z)
                or w.point_blocked(ahead.x, ahead.y, ahead.z)):
            break
        best = p
    best.y -= r + 0.15 * bird.size
    fy = w.surface_y(best.x, best.z, below=best.y + 0.6)
    if best.y < fy:
        best.y = fy
    x, y, z = w.clamp_bounds(best.x, best.y, best.z)
    x, y, z = w.free_spot(x, y, z, r)
    return Vec3(x, y, z)


def do_teleport(battle, bird, dest, color):
    fx = battle.fx
    fx.burst(bird.center(), color, 16, 6, 0.5, 0.22, gravity=0, mesh="box")
    fx.sphere(bird.center(), 1.4, color, 0.3, 0.5)
    bird.pos = dest
    bird.vel = Vec3(bird.vel.x * 0.3, 0, bird.vel.z * 0.3)
    bird.model.position = dest
    fx.burst(bird.center(), color, 16, 6, 0.5, 0.22, gravity=0)
    fx.sphere(bird.center(), 1.8, color, 0.35, 0.5)
    battle.sfx_at("whoosh", dest, 0.9)


def aoe_hit(battle, bird, center, radius, dmg, color, ab_type=None, element=None, knock=0.0,
            slow=0.0, slow_amount=0.5, ring=True, daze=0.0):
    hits = enemies_in_radius(battle, bird, center, radius)
    for e in hits:
        kd = e.center() - center
        kd.y = max(kd.y, 0.0) + 0.4
        bird.deal(e, dmg, ab_type, element, kd, knock, daze=daze)
        if slow > 0:
            e.add_status("slow", slow, amount=slow_amount)
    battle.hit_breakables_in(center, radius, dmg, bird)
    if ring:
        battle.fx.ring(Vec3(center.x, battle.world.surface_y(center.x, center.z, below=center.y + 1), center.z),
                       radius, color, 0.45)
        battle.fx.sphere(center, radius * 0.55, color, 0.3, 0.35)
    return hits


# ═══════════════════════════════════════════════════════════════════════════
#  СЛОТЫ
# ═══════════════════════════════════════════════════════════════════════════

def use_slot(battle, bird, i):
    if not bird.slot_ready(i):
        return False
    ab_type = bird.abilities[i]
    ab = D.ABILITIES[ab_type]
    fn = KINDS.get(ab["kind"])
    if fn is None:
        return False
    ok = fn(battle, bird, ab_type, ab)
    if ok is False:
        return False
    bird.cds[i] = bird.cd_max[i]
    battle.on_ability(bird, i, ab_type)
    return True


def _melee(battle, bird, ab_type, ab):
    origin = bird.center()
    d = bird.aim_dir()
    rng = ab["range"] * max(1.0, bird.size * 0.9)
    hits = enemies_in_cone(battle, bird, origin, d, rng, ab["arc"])
    dmg = _dmg(bird, ab_type)
    tip = origin + d * min(rng, 1.6)
    if hits:
        t = hits[0]
        bird.deal(t, dmg, ab_type, None, d, 2.5)
        battle.fx.burst(t.center(), "#ffffff", 7, 5, 0.3, 0.16)
        battle.sfx_at("hit", t.center(), 0.8)
        battle.hitstop(D.COMBAT["hitstop_hit"], bird, t)
    else:
        battle.fx.burst(tip, "#e6edf7", 3, 2.5, 0.2, 0.1, gravity=0)
    if ab.get("breaks"):
        battle.melee_breakables(bird, origin, d, rng + 0.6, ab["arc"] + 20, dmg)
    battle.sfx_at(ab.get("sfx", "peck"), origin, 0.8)
    bird.model.jab()
    return True


def _combo(battle, bird, ab_type, ab):
    def hit(k):
        if not bird.alive:
            return
        origin = bird.center()
        d = bird.aim_dir()
        hits = enemies_in_cone(battle, bird, origin, d, ab["range"] * max(1.0, bird.size * 0.9), ab["arc"])
        if hits:
            t = hits[0]
            bird.deal(t, _dmg(bird, ab_type), ab_type, None, d, 1.5)
            battle.fx.burst(t.center(), ab["color"], 6, 5, 0.25, 0.15)
            battle.sfx_at("hit", t.center(), 0.7, pitch=1.0 + k * 0.08)
        battle.melee_breakables(bird, origin, d, ab["range"] + 0.6, ab["arc"] + 20, _dmg(bird, ab_type))
        battle.sfx_at("peck", origin, 0.7, pitch=1.0 + k * 0.1)
        bird.model.jab()

    for k in range(ab["hits"]):
        battle.schedule(k * ab["interval"], lambda k=k: hit(k))
    return True


def _dash(battle, bird, ab_type, ab):
    d = bird.aim_dir()
    if bird.state != "fly":
        d = Vec3(d.x, max(0.15, d.y), d.z)
        if bird.flies:
            bird.state = "fly"
    d = d.normalized()
    speed = ab["dist"] / ab["dur"]
    hit = set()
    dmg = _dmg(bird, ab_type)
    rr = ab.get("ram_radius", 1.8)

    def tick(b, dt):
        battle.fx.trail(b.center(), ab["color"], 0.22, 0.3)
        for e in enemies_in_radius(battle, b, b.center(), rr):
            if e not in hit:
                hit.add(e)
                b.deal(e, dmg, ab_type, None, d, 8.0)
                battle.fx.burst(e.center(), ab["color"], 8, 6, 0.3, 0.18)
                battle.hitstop(D.COMBAT["hitstop_hit"], b, e)

    bird.forced = {"vel": d * speed, "t": ab["dur"], "tick": tick, "stop_on_wall": True}
    bird.add_status("iframe", ab.get("iframes", 0.25))
    battle.sfx_at("dash", bird.pos, 0.9)
    battle.on_dash(bird)
    return True


def _lunge(battle, bird, ab_type, ab):
    element = _elem(bird, ab)
    d = bird.aim_dir()
    if bird.state != "fly":
        d = Vec3(d.x, max(0.05, d.y), d.z)
    d = d.normalized()
    speed = ab["dist"] / ab["dur"]
    color = D.ELEMENTS[element]["color"] if element else ab["color"]
    done = {"v": False}

    def finish(b):
        if done["v"]:
            return
        done["v"] = True
        aoe_hit(battle, b, b.center() + d * 1.0, ab["radius"], _dmg(b, ab_type), color, ab_type, element, 4.0)

    def tick(b, dt):
        battle.fx.trail(b.center(), color, 0.25, 0.35)
        if enemies_in_radius(battle, b, b.center() + d * 0.8, 1.2):
            b.forced["t"] = 0.0

    bird.forced = {"vel": d * speed, "t": ab["dur"], "tick": tick, "on_end": finish, "stop_on_wall": True}
    battle.sfx_at("dash", bird.pos, 0.9)
    return True


def _cone(battle, bird, ab_type, ab):
    origin = bird.center()
    d = bird.aim_dir()
    hits = enemies_in_cone(battle, bird, origin, d, ab["range"], ab["arc"])
    dmg = _dmg(bird, ab_type)
    total = 0.0
    for e in hits:
        total += bird.deal(e, dmg, ab_type, None, d, ab.get("knock", 0.0), daze=ab.get("daze", 0.0))
        if ab.get("drain_stamina"):
            e.stamina = 0.0
            e.stam_delay = 1.5
    if ab.get("lifesteal") and total > 0:
        bird.heal(total * ab["lifesteal"], bird)
    battle.melee_breakables(bird, origin, d, ab["range"], ab["arc"], dmg)
    # эффект конуса
    n = int(14 * battle.quality["particles"]) + 4
    for k in range(n):
        yaw = yaw_of(d) + random.uniform(-ab["arc"] / 2, ab["arc"] / 2)
        pitch = math.degrees(math.asin(D.clamp(d.y, -1, 1))) + random.uniform(-10, 10)
        v = look_dir(yaw, pitch) * random.uniform(ab["range"] * 1.2, ab["range"] * 2.4)
        battle.fx._add("box", origin + d * 0.6, 0.45, v, 0, 2.0, 0.25, 0.05, ab["color"], 0.9, 300)
    battle.sfx_at(ab.get("sfx", "hit"), origin, 0.9)
    if hits:
        battle.hitstop(D.COMBAT["hitstop_hit"], bird, hits[0])
    return True


def _projectile(battle, bird, ab_type, ab):
    d = bird.aim_dir()
    origin = bird.eye() + d * 0.8
    count = ab["count"]
    spread = ab["spread"]
    speed = ab["speed"] * bird.mods["proj_speed_mul"]
    if "focus" in bird.status:
        speed *= bird.cls_skill.get("proj_speed", 1.4)
    base_yaw = yaw_of(d)
    base_pitch = math.degrees(math.asin(D.clamp(d.y, -1, 1)))
    dmg = _dmg(bird, ab_type)
    element = _elem(bird, ab)
    tgt = bird.target if (bird.target is not None and bird.target.alive and not bird.is_player) else None
    for k in range(count):
        off = 0.0 if count == 1 else (k / (count - 1) - 0.5) * spread
        dirv = look_dir(base_yaw + off, base_pitch + (random.uniform(-3, 3) if count > 3 else 0))
        battle.projectiles.spawn(bird, origin, dirv, speed, dmg, ab["radius"], ab["life"], ab.get("homing", 0.0),
                                 ab.get("pierce", False), element, ab.get("proj", "feather"), ab["color"], ab_type,
                                 knock=2.0, target=tgt)
    battle.sfx_at(ab.get("sfx", "shoot"), origin, 0.9)
    return True


def _radial(battle, bird, ab_type, ab):
    origin = bird.center()
    element = _elem(bird, ab)
    color = D.ELEMENTS[element]["color"] if element else ab["color"]
    dmg = _dmg(bird, ab_type)
    n = ab["count"]
    for k in range(n):
        yaw = bird.yaw + k * 360.0 / n
        for pitch in ((0.0,) if bird.state != "fly" else (-12.0, 8.0))[:1]:
            battle.projectiles.spawn(bird, origin, look_dir(yaw, pitch), ab["speed"] * bird.mods["proj_speed_mul"],
                                     dmg, ab["radius"], ab["life"], 0.8, False, element, ab.get("proj", "feather"),
                                     color, ab_type, knock=3.0)
    battle.fx.ring(origin, 6.0, color, 0.4, y=0)
    battle.sfx_at(ab.get("sfx", "ult"), origin, 1.0)
    return True


def _teleport(battle, bird, ab_type, ab):
    dest = teleport_target(battle, bird, ab["dist"])
    do_teleport(battle, bird, dest, ab["color"])
    aoe_hit(battle, bird, bird.center(), _rad(bird, ab_type), _dmg(bird, ab_type), ab["color"], ab_type, None, 6.0)
    return True


def _leap(battle, bird, ab_type, ab):
    target = aim_point(battle, bird, ab["range"])
    start = Vec3(bird.pos.x, bird.pos.y, bird.pos.z)
    T = ab.get("leap_time", 0.45)
    delta = target - start
    vel = Vec3(delta.x / T, delta.y / T, delta.z / T)
    state = {"t": 0.0}
    if bird.flies:
        bird.state = "fly"

    def tick(b, dt):
        state["t"] += dt
        k = state["t"] / T
        arc = 4.0 * 5.0 * (1 - 2 * k)  # производная параболы высотой 5
        b.pos.y += arc * dt
        battle.fx.trail(b.center(), ab["color"], 0.2, 0.3)

    def finish(b):
        # приземляемся там, куда реально долетели (стены по пути больше не пропускают)
        w = battle.world
        x, z = b.pos.x, b.pos.z
        y = max(b.pos.y, w.surface_y(x, z, below=b.pos.y + 1.0))
        if abs(x - target.x) < 1.0 and abs(z - target.z) < 1.0:
            y = max(target.y, w.surface_y(x, z, below=target.y + 1.0))
        b.pos = Vec3(*w.free_spot(x, y, z, b.r))
        aoe_hit(battle, b, b.pos + Vec3(0, 0.6, 0), _rad(b, ab_type), _dmg(b, ab_type), ab["color"], ab_type, None,
                ab.get("knock", 10.0))
        battle.fx.shards(b.pos + Vec3(0, 0.3, 0), "#a8a29e", 16, 0.35)
        battle.shake_at(b.pos, 0.35)
        battle.sfx_at("nova", b.pos, 1.0)

    bird.forced = {"vel": vel, "t": T, "tick": tick, "on_end": finish, "stop_on_wall": False}
    battle.sfx_at("whoosh", bird.pos, 0.8)
    return True


def _dive(battle, bird, ab_type, ab):
    if not bird.flies:
        return _dash(battle, bird, "dash", D.ABILITIES["dash"])
    d = look_dir(bird.intent.yaw, min(bird.intent.pitch, ab.get("pitch", -35.0)))
    speed = bird.spd * ab["speed_mul"]
    done = {"v": False}
    bird.state = "fly"

    def finish(b):
        if done["v"]:
            return
        done["v"] = True
        aoe_hit(battle, b, b.center(), _rad(b, ab_type), _dmg(b, ab_type), ab["color"], ab_type, None, 12.0)
        battle.shake_at(b.pos, 0.3)
        battle.fx.feathers(b.center(), b.model.cols["wing"], 8)

    def tick(b, dt):
        battle.fx.trail(b.center(), ab["color"], 0.3, 0.3)
        if enemies_in_radius(battle, b, b.center(), 1.6) or b.on_ground:
            b.forced["t"] = 0.0

    bird.forced = {"vel": d * speed, "t": ab["dur"], "tick": tick, "on_end": finish, "stop_on_wall": True,
                   "pose": "dive"}
    bird.add_status("iframe", 0.15)
    battle.sfx_at("dash", bird.pos, 1.0, pitch=0.8)
    battle.on_dash(bird)
    return True


def _aoe(battle, bird, ab_type, ab):
    center = bird.center()
    radius = _rad(bird, ab_type)
    dmg = _dmg(bird, ab_type)
    element = _elem(bird, ab) if ab.get("element") else None
    color = D.ELEMENTS[element]["color"] if element else ab["color"]
    if ab.get("ticks"):
        n = ab["ticks"]
        per = dmg / n

        def tick(k):
            if not bird.alive:
                return
            c = bird.center()
            aoe_hit(battle, bird, c, radius, per, color, ab_type, None, 3.0, ring=(k == 0))
            for j in range(int(10 * battle.quality["particles"]) + 3):
                a = random.uniform(0, math.tau)
                rr = random.uniform(1, radius)
                battle.fx._add("feather", c + Vec3(math.cos(a) * rr, random.uniform(-0.5, 1.2), math.sin(a) * rr), 0.5,
                               Vec3(-math.sin(a) * 9, 1, math.cos(a) * 9), 0, 1.0, (0.3, 0.3, 0.4), (0.1, 0.1, 0.1),
                               color, 1.0, 500)
            battle.sfx_at("flap", c, 0.8, pitch=1.2 + k * 0.1)

        for k in range(n):
            battle.schedule(k * ab["tick_interval"], lambda k=k: tick(k))
        battle.sfx_at(ab.get("sfx", "ult"), center, 1.0)
        return True
    hits = aoe_hit(battle, bird, center, radius, dmg, color, ab_type, element, ab.get("knock", 4.0),
                   ab.get("slow", 0.0), ab.get("slow_amount", 0.5))
    if ab.get("extend"):
        for e in hits:
            for el in ("burn", "poison", "frost", "slow"):
                if el in e.status:
                    e.status[el]["t"] += ab["extend"]
    if ab.get("rage"):
        bird.add_status("rage", D.rage_duration(ab["rage"], bird.mods))
    if ab.get("shield_pct"):
        bird.add_shield(bird.max_hp * ab["shield_pct"], ab.get("shield_dur", 4.0))
        battle.fx.sphere(center, 2.4, D.UI["shield"], 0.6, 0.4)
    if ab.get("hyper"):
        battle.fx.ring(center, radius * 1.15, "#ffffff", 0.6)
        battle.fx.burst(center, color, 40, 14, 0.8, 0.35, gravity=-4)
        battle.shake_at(center, 0.6)
    else:
        battle.fx.burst(center, color, 16, 9, 0.5, 0.22, gravity=-3)
    battle.sfx_at(ab.get("sfx", "nova"), center, 1.0)
    return True


def _chain(battle, bird, ab_type, ab):
    origin = bird.eye()
    d = bird.aim_dir()
    n = D.chain_targets(ab_type, bird.mods)
    first = None
    if bird.target is not None and bird.target.alive and not bird.is_player:
        if (bird.target.center() - origin).length() <= ab["range"]:
            first = bird.target
    if first is None:
        cand = enemies_in_cone(battle, bird, origin, d, ab["range"], 50.0)
        first = cand[0] if cand else None
    if first is None:
        # ни в кого — разряд в пустоту
        end = origin + d * ab["range"] * 0.6
        battle.fx.lightning(origin, end, ab["color"], 0.2, 0.1)
        battle.sfx_at("zap", origin, 0.7)
        return True
    dmg = _dmg(bird, ab_type)
    hit = []
    cur = first
    prev = origin
    k = 0
    while cur is not None and k < n:
        battle.fx.lightning(prev, cur.center(), ab["color"], 0.28, 0.12 if not ab.get("hyper") else 0.18)
        bird.deal(cur, dmg * ((1 - ab["falloff"]) ** k), ab_type, None, cur.center() - prev, 1.5)
        battle.fx.burst(cur.center(), ab["color"], 8, 6, 0.3, 0.15)
        hit.append(cur)
        prev = cur.center()
        nxt, nd = None, ab["jump"]
        for e in battle.enemies_of(bird):
            if e in hit:
                continue
            dist = (e.center() - prev).length()
            if dist < nd:
                nxt, nd = e, dist
        cur = nxt
        k += 1
    battle.sfx_at("zap", origin, 1.0)
    if ab.get("hyper"):
        battle.shake_at(origin, 0.4)
    return True


def _heal(battle, bird, ab_type, ab):
    center = bird.center()
    if ab.get("team"):
        targets = battle.allies_of(bird, include_self=True)
    else:
        r = _rad(bird, ab_type)
        targets = [a for a in battle.allies_of(bird, include_self=True) if (a.center() - center).length() <= r]
    for a in targets:
        a.heal(a.max_hp * ab["heal_pct"], bird)
        if ab.get("cleanse"):
            a.cleanse()
        if ab.get("shield_pct"):
            a.add_shield(a.max_hp * ab["shield_pct"], ab.get("shield_dur", 4.0))
        battle.fx.burst(a.center(), "#4ade80", 10, 4, 0.7, 0.2, gravity=3)
    pr = _rad(bird, ab_type, "pulse_radius")
    if pr > 0 and ab["mult"] > 0:
        aoe_hit(battle, bird, center, pr, _dmg(bird, ab_type), ab["color"], ab_type, None, 3.0, ring=False)
    radius = _rad(bird, ab_type) if not ab.get("team") else 6.0
    battle.fx.ring(center, radius, "#4ade80", 0.6)
    battle.fx.sphere(center, 1.6, "#bbf7d0", 0.4, 0.35)
    battle.sfx_at("heal", center, 1.0)
    return True


def _buff(battle, bird, ab_type, ab):
    if ab.get("ward"):
        bird.add_status("ward", ab["ward"])
        battle.fx.sphere(bird.center(), 2.2, ab["color"], 0.7, 0.45)
    battle.sfx_at(ab.get("sfx", "shield"), bird.pos, 0.9)
    return True


def _meteor(battle, bird, ab_type, ab):
    center = aim_point(battle, bird, ab["range"])
    n = ab.get("count", 1)
    radius = _rad(bird, ab_type)
    dmg = _dmg(bird, ab_type)
    right = flat_dir(bird.yaw + 90)
    for k in range(n):
        off = 0.0 if n == 1 else (k - (n - 1) / 2) * ab.get("spread", 8.0)
        p = center + right * off
        p.y = battle.world.surface_y(p.x, p.z, below=p.y + 2.0)
        battle.fx.marker(p, radius, ab["color"], ab["delay"] + 0.1)
        start = p + Vec3(random.uniform(-6, 6), 34, random.uniform(-6, 6))
        speed = (p - start).length() / ab["delay"]
        battle.projectiles.spawn(bird, start, p - start, speed, 0.0, 0.1, ab["delay"] + 0.05, 0.0, True, None, "meteor",
                                 ab["color"], ab_type)

        def boom(p=p):
            aoe_hit(battle, bird, p + Vec3(0, 0.8, 0), radius, dmg, ab["color"], ab_type, "burn", 10.0)
            battle.fx.burst(p + Vec3(0, 0.5, 0), ab["color"], 30, 12, 0.9, 0.35, gravity=-12,
                            colors=["#fb923c", "#fde047", "#ef4444", "#78350f"])
            battle.fx.shards(p, "#57534e", 10, 0.4)
            battle.shake_at(p, 0.55)
            battle.sfx_at("meteor", p, 1.0)

        battle.schedule(ab["delay"] + k * 0.12, boom)
    battle.sfx_at("whoosh", bird.pos, 0.8, pitch=0.7)
    return True


def _beam(battle, bird, ab_type, ab):
    charge = ab.get("charge", 0.25)
    battle.fx.sphere(bird.eye(), 1.2, ab["color"], charge, 0.6)
    battle.sfx_at("hyper", bird.pos, 0.9)

    def fire():
        if not bird.alive:
            return
        o = bird.eye()
        d = bird.aim_dir()
        rng = ab["range"]
        hit = battle.world.ray_hit(o, o + d * rng, 1.0)
        L = rng * (hit if hit is not None else 1.0)
        end = o + d * L
        width = ab["width"]
        dmg = _dmg(bird, ab_type)
        for e in battle.enemies_of(bird):
            to = e.center() - o
            t = to.dot(d)
            if t < 0 or t > L:
                continue
            perp = (to - d * t).length()
            if perp <= width + e.hit_r * 0.6:
                bird.deal(e, dmg, ab_type, None, d, 6.0)
                battle.fx.burst(e.center(), ab["color"], 12, 8, 0.4, 0.2)
        for br in battle.world.breakables:
            if br.alive:
                to = br.center() - o
                t = to.dot(d)
                if 0 <= t <= L and (to - d * t).length() <= width + br.radius:
                    battle.hit_breakable(br, dmg, bird)
        battle.fx.beam(o + d * 0.6, end, width * 1.2, ab["color"], 0.4)
        battle.fx.beam(o + d * 0.6, end, width * 0.45, "#ffffff", 0.3)
        battle.fx.burst(end, ab["color"], 16, 8, 0.5, 0.25)
        battle.shake_at(o, 0.45)
        battle.sfx_at("zap", o, 1.0, pitch=0.7)

    battle.schedule(charge, fire)
    return True


KINDS = {
    "melee": _melee, "combo": _combo, "dash": _dash, "lunge": _lunge, "cone": _cone,
    "projectile": _projectile, "radial": _radial, "teleport": _teleport, "leap": _leap,
    "dive": _dive, "aoe": _aoe, "chain": _chain, "heal": _heal, "buff": _buff,
    "meteor": _meteor, "beam": _beam,
}


# ═══════════════════════════════════════════════════════════════════════════
#  НАВЫКИ КЛАССОВ (C)
# ═══════════════════════════════════════════════════════════════════════════

def skill_ready(bird):
    sk = bird.cls_skill
    if sk.get("hold"):
        return bird.alive
    return bird.alive and bird.skill_cd <= 0 and bird.forced is None


def use_skill(battle, bird):
    sk = bird.cls_skill
    if sk.get("hold") or not skill_ready(bird):
        return False
    sid = sk["id"]
    color = D.CLASSES[bird.cls]["color"]
    if sid == "shadow_dash":
        dest = teleport_target(battle, bird, sk["dist"])
        do_teleport(battle, bird, dest, "#7c3aed")
        aoe_hit(battle, bird, bird.center(), sk["radius"], bird.dmg * sk["mult"], "#a78bfa", None, None, 5.0)
    elif sid == "heal":
        c = bird.center()
        for a in battle.allies_of(bird, include_self=True):
            if (a.center() - c).length() <= sk["radius"]:
                a.heal(a.max_hp * sk["heal_pct"], bird)
                battle.fx.burst(a.center(), "#4ade80", 10, 4, 0.7, 0.2, gravity=3)
        battle.fx.ring(c, sk["radius"], "#4ade80", 0.6)
        battle.sfx_at("heal", c, 1.0)
    elif sid == "rage":
        bird.add_status("rage", D.rage_duration(sk["dur"], bird.mods))
        battle.fx.burst(bird.center(), "#f97316", 16, 6, 0.6, 0.22, gravity=2)
        battle.sfx_at("nova", bird.pos, 0.8, pitch=1.3)
    elif sid == "focus":
        bird.add_status("focus", sk["dur"])
        battle.fx.sphere(bird.center(), 1.8, "#a78bfa", 0.5, 0.4)
        battle.sfx_at("shield", bird.pos, 0.8, pitch=1.4)
    elif sid == "arcane_shift":
        dest = teleport_target(battle, bird, sk["dist"])
        do_teleport(battle, bird, dest, "#b07aff")
        for e in enemies_in_radius(battle, bird, bird.center(), sk["mark_radius"]):
            e.add_status("mark", sk["mark_dur"])
            battle.fx.ring(e.pos, 1.2, "#b07aff", 0.6, y=0.2)
        battle.fx.ring(bird.pos, sk["mark_radius"], "#b07aff", 0.5)
    else:
        return False
    bird.skill_cd = sk["cd"] * bird.mods["cd_mul"]
    battle.on_skill(bird)
    return True
