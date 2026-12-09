# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.8 — ui.py
Экраны: загрузка, главное меню (жест админки на логотипе), ангар (3D-подиум,
орбита, карточки с превью, фильтры/сортировка/поиск, панели способностей,
скинов и эволюции, прокачка), магазин (яйца в гнезде, пити, кинематик
вылупления, предметы), выбор боя, итоги, настройки, админ-панель, тосты,
модальные подтверждения.
"""

import math
import random
import time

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
    e = Entity(parent=parent, model="quad", scale=(ar() * 1.02, 1.02), color=M.col(color, alpha), z=z)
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
        self.fx = M.Effects(0.7, parent=self.root)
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
        M.set_lighting(sun_dir=(0.45, -0.85, 0.55), sun_col="#fff4e6", amb_col="#5a6a90", fog_col="#070912",
                       fog_density=0.010, sun_power=1.0, amb_power=1.0)
        window.color = M.col("#070912")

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

    # ── птица ────────────────────────────────────────────────────────────
    def set_bird(self, bird_id, skin=0, evolved=False, instant=False, statue=False):
        key = (bird_id, skin, evolved)
        if key == self.bird_key and self.bird is not None:
            self.bird.set_visible(True)
            return
        if self.bird is not None:
            self.old.append([self.bird, 0.0])
        self.bird_key = key
        b = M.BirdModel(bird_id, skin, evolved, parent=self.root,
                        particles=self.game.quality()["particles"] > 0.3)
        b.scale = 1.15 * D.get_bird(bird_id).get("size", 1.0)
        self.target_scale = b.scale_x
        b.rotation_y = 0
        self.bird = b
        self.appear_t = 1.0 if instant else 0.0
        if not instant:
            b.scale = 0.001
            self.fx.burst(Vec3(0, 0.6, 0), UI["cyan"], 14, 4, 0.6, 0.12, gravity=1)
        h = b.height * self.target_scale
        r = b.radius * self.target_scale
        self.cy_t = h * 0.52
        hf = math.radians(camera.fov)
        vf = 2 * math.atan(math.tan(hf / 2) / max(ar(), 0.1))
        extent = max(h * 0.62, r * 1.05, 0.7)
        self.dist_t = extent / math.tan(vf / 2) * 1.45
        if instant:
            self.cy, self.dist = self.cy_t, self.dist_t

    def clear_bird(self):
        if self.bird is not None:
            self.old.append([self.bird, 0.0])
        self.bird = None
        self.bird_key = None

    # ── гнездо для магазина ──────────────────────────────────────────────
    def show_nest(self, on=True):
        if on:
            self.mode = "nest"
            if self.nest is None:
                self.nest = Entity(parent=self.root)
                M.build_nest(self.nest)
                self.egg = M.EggModel(parent=self.nest, y=0.25)
                self.egg.scale = 1.0
            self.nest.enabled = True
            self.nest.position = (0, 0, 0)
            self.podium.enabled = False
            self.clear_bird()
            self.cy_t = 1.0
            self.dist_t = 5.6
        else:
            self.mode = "bird"
            if self.nest is not None:
                self.nest.enabled = False
            self.podium.enabled = True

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
        # подиум: пульс кольца
        t = time.time()
        if self.podium.enabled:
            self.podium.rim.set_shader_input("emissive", 0.7 + 0.3 * math.sin(t * 2.0))
        # летающие пылинки
        self.mote_t += dt * 6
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
    """Логотип с секретным жестом: 3 коротких + 3 длинных клика."""

    def __init__(self, parent, pos, scale=1.0, on_gesture=None):
        super().__init__(parent=parent, position=(pos[0], pos[1], -0.02), scale=scale)
        self.t1 = M.label("BIRD GAME", self, (-0.24, 0.0), 3.4, UI["text"], origin=(-0.5, 0), bold=True)
        w = M.text_width(self.t1)
        self.t2 = M.label("3", self, (-0.24 + w + 0.012, 0.004), 4.2, UI["cyan"], origin=(-0.5, 0), bold=True)
        w2 = M.text_width(self.t2)
        self.badge = M.Chip("v3.8", self, (-0.24 + w + w2 + 0.03, 0.03), UI["magenta"], "#ffffff", h=0.03, scale=0.75)
        self.sub = M.label("ПЕРНАТЫЕ ВОЙНЫ МАГИСТРАЛЬСКА", self, (-0.24, -0.052), 0.82, UI["text_dim"], origin=(-0.5, 0))
        self.hit = Entity(parent=self, model="quad", scale=(w + w2 + 0.1, 0.13), x=-0.24 + (w + w2) / 2 + 0.02,
                          color=M.col("#000000", 0.0), collider="box", z=0.01)
        self.on_gesture = on_gesture
        self.seq = []
        self.t_down = None
        self.seq_t0 = 0.0
        self.pulse = 0.0

    def input(self, key):
        if key == "left mouse down" and self.hit.hovered:
            self.t_down = time.time()
        elif key == "left mouse up" and self.t_down is not None:
            dur = time.time() - self.t_down
            self.t_down = None
            now = time.time()
            if not self.seq or now - self.seq_t0 > D.ADMIN_GESTURE_TIMEOUT:
                self.seq = []
                self.seq_t0 = now
            if dur <= D.ADMIN_SHORT_MAX:
                self.seq.append("s")
            elif dur >= D.ADMIN_LONG_MIN:
                self.seq.append("l")
            else:
                self.seq = []
                return
            self.pulse = 0.15
            n = len(self.seq)
            if self.seq != D.ADMIN_GESTURE[:n]:
                self.seq = [] if self.seq[-1] != "s" else ["s"]
                self.seq_t0 = now
            elif n == len(D.ADMIN_GESTURE):
                self.seq = []
                if self.on_gesture:
                    self.on_gesture()

    def update(self):
        from ursina import time as utime
        t = time.time()
        self.t2.color = M.col(D.mix_hex(UI["cyan"], UI["magenta"], 0.5 + 0.5 * math.sin(t * 1.3)))
        if self.pulse > 0:
            self.pulse -= utime.dt
            self.scale = 1.0 + self.pulse * 0.2
        else:
            self.scale = 1.0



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
        self.root = Entity(parent=camera.ui, z=-0.95)
        fullscreen_rect(self.root, UI["bg"], 1.0, z=0.05, collider=True)
        a = ar()
        for i in range(14):
            M.ui_rect(self.root, (random.uniform(-a / 2, a / 2), random.uniform(-0.5, 0.5)),
                      (random.uniform(0.002, 0.004), random.uniform(0.002, 0.004)), UI["cyan"], 0.4, z=0.04)
        Logo(self.root, (-0.27, 0.12), 1.0)
        M.label(title, self.root, (0, -0.06), 1.1, UI["cyan"], origin=(0, 0.5), bold=True)
        self.bar = M.Bar(self.root, (0, -0.12), (0.6, 0.016), UI["cyan"], radius=0.008, border=UI["border"], value=0)
        self.step = M.label("", self.root, (0, -0.15), 0.8, UI["text_dim"], origin=(0, 0.5))
        tip = tip or random.choice(D.LOADING_TIPS)
        M.label("Совет: " + tip, self.root, (0, -0.33), 0.85, UI["text_mute"], origin=(0, 0.5))
        if subtitle:
            M.label(subtitle, self.root, (0, -0.21), 0.85, UI["text"], origin=(0, 0.5))
        self.value = 0.0

    def set(self, frac, text=""):
        self.value = max(self.value, D.clamp(frac, 0, 1))
        self.bar.set(self.value)
        if text:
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
        self.logo = Logo(self.root, (lx - 0.06, 0.34), 1.0, on_gesture=game.open_admin)
        M.Btn("ИГРАТЬ", self.root, (lx, 0.16), (0.5, 0.095), color="#0b3b4a", accent=UI["cyan"], bold=True,
              text_scale=1.7, on_click=lambda: game.goto("select"))
        ready = s.upgrade_ready(s.selected)
        M.Btn("АНГАР" + ("  (!)" if ready else ""), self.root, (lx, 0.055), (0.5, 0.065), on_click=lambda: game.goto("hangar"),
              text_scale=1.05)
        M.Btn("МАГАЗИН", self.root, (lx, -0.02), (0.5, 0.065), on_click=lambda: game.goto("shop"), text_scale=1.05,
              accent=UI["amber"])
        M.Btn("НАСТРОЙКИ", self.root, (lx, -0.095), (0.5, 0.065), on_click=lambda: game.goto("settings"),
              text_scale=1.05)
        M.Btn("ВЫХОД", self.root, (lx, -0.17), (0.5, 0.055), on_click=game.ask_quit, color="#1a0f18",
              accent=UI["red"], text_scale=0.95)
        # новости
        news = M.Panel(self.root, (lx, -0.345), (0.5, 0.2), alpha=0.82)
        M.label("НОВОСТИ", news, (-0.235, 0.085), 0.8, UI["cyan"], bold=True)
        for i, (ver, txt) in enumerate(D.NEWS[:3]):
            y = 0.055 - i * 0.05
            M.Chip(ver, news, (-0.235, y - 0.008), UI["violet"], "#0b1222", h=0.022, scale=0.55)
            M.label(wrap(txt, 50), news, (-0.18, y), 0.58, UI["text_dim"])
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
        M.label("BIRD GAME 3 v3.8 · процедурные модели, текстуры и звук · прогресс: save.json · P/ESC — пауза в бою",
                self.root, (0, -0.48), 0.62, UI["text_mute"], origin=(0, 0))
        self.top = None

    def update(self, dt):
        pass

    def input(self, key):
        pass

    def destroy(self):
        destroy(self.root)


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
            M.label("Не открыта — выпадает из яиц в магазине", P, (x0, y), 0.78, UI["text_mute"])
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
            M.Btn("В МАГАЗИН", P, (0, -0.35), (0.4, 0.065), accent=UI["amber"], bold=True,
                  on_click=lambda: self.game.goto("shop"))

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
        for i, sk in enumerate(skins):
            x = -0.28 + w / 2 + i * (w + 0.01)
            c = D.bird_colors(bid, i, bool(st and st["evolved"]))
            btn = M.Btn("", P, (x, -0.01), (w, 0.12), color="#101a30", border=UI["cyan"] if i == cur else "#26324a",
                        on_click=lambda i=i: self._skin(i))
            for k, key in enumerate(("body", "wing", "belly", "accent")):
                M.ui_rect(P, (x - w / 2 + 0.02 + k * 0.022, 0.02), (0.018, 0.018), c[key], 1.0, 0.004, z=-0.07)
            M.label(sk["name"], P, (x, -0.02), 0.65, UI["text"], origin=(0, 0), z=-0.07)
            fx = "частицы и сияние" if sk.get("particles") else ("сияние" if sk.get("glow") else "")
            if fx:
                M.label(fx, P, (x, -0.045), 0.5, UI["amber"], origin=(0, 0), z=-0.07)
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
        self.top = TopBar(game, self.root, "МАГАЗИН", back=lambda: game.goto("menu"))
        self.ui = Entity(parent=self.root)
        self._build()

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
        game.audio.duck_music(0.35, 7.0)
        self.rarity = res["rarity"]
        self.rcol = D.RARITIES[self.rarity]["color"]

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
            self.egg.set_crack({1: 0.34, 2: 0.66, 3: 0.95}[n])
            if not silent:
                g.audio.play("crack", 0.9 + n * 0.1, pitch=0.9 + n * 0.1)
            st.fx.burst(Vec3(0, 1.2, 0), D.EGGS[self.egg_id]["shell"], 4 + n * 3, 3, 0.5, 0.08, gravity=-8)
        elif k == "flash":
            self.flash.color = M.col("#ffffff", 0.95)
            g.audio.play("shatter", 1.0)
            self.egg.enabled = False
            st.fx.shards(Vec3(0, 1.0, 0), D.EGGS[self.egg_id]["shell"], 26, 0.25)
            st.fx.burst(Vec3(0, 1.0, 0), self.rcol, 30, 7, 1.0, 0.16, gravity=-2)
        elif k == "silhouette":
            bid = self.res["bird"]
            bst = g.save.bird(bid)
            self.bird = M.BirdModel(bid, 0, bool(bst and bst["evolved"]), parent=st.root,
                                    particles=g.quality()["particles"] > 0.3)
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
        elif k == "color":
            if not silent:
                g.audio.play("whoosh", 0.7)
        elif k == "name":
            self._show_name()
            if self.rarity >= 4:
                g.audio.play("fanfare", 1.0)
            else:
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

    def update(self, dt):
        self.t += dt
        TL = self.TL
        st = self.game.stage
        for k in ("land", "crack1", "crack2", "crack3", "flash", "silhouette", "color", "name", "result"):
            if self._at(k):
                self._event(k)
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
        if self.bird is not None:
            destroy(self.bird)
            self.bird = None
        st.hatch_bird = None
        destroy(self.root)


# ═══════════════════════════════════════════════════════════════════════════
#  ВЫБОР БОЯ
# ═══════════════════════════════════════════════════════════════════════════

class SelectScreen:
    def __init__(self, game):
        self.game = game
        s = game.save
        self.root = Entity(parent=camera.ui)
        game.stage.activate(orbit=False, offset=0.0)
        st = s.bird(s.selected)
        game.stage.set_bird(s.selected, st["skin"], st["evolved"])
        game.stage.deactivate()
        game.stage.root.enabled = True
        game.stage.offset_t = 0.0
        last = s.last
        self.mode = last.get("mode", "br") if last.get("mode") in D.MODES else "br"
        self.map = last.get("map")
        self.diff = last.get("difficulty", "normal") if last.get("difficulty") in D.DIFFICULTIES else "normal"
        self._fix_map()
        game.audio.play_music("menu")
        self.top = TopBar(game, self.root, "ВЫБОР БОЯ", back=lambda: game.goto("menu"))
        fullscreen_rect(self.root, UI["bg"], 0.72, z=0.1)
        self.ui = Entity(parent=self.root)
        self._build()

    def _fix_map(self):
        maps = D.maps_for_mode(self.mode)
        if self.map not in maps:
            self.map = maps[0]

    def _build(self):
        destroy(self.ui)
        self.ui = Entity(parent=self.root)
        a = ar()
        g = self.game
        s = g.save
        x0 = -a / 2 + 0.05
        M.label("РЕЖИМ", self.ui, (x0, 0.38), 1.0, UI["cyan"], bold=True)
        w = (a - 0.1 - 0.03) / 4
        for i, mid in enumerate(D.MODE_ORDER):
            md = D.MODES[mid]
            x = x0 + w / 2 + i * (w + 0.01)
            sel = mid == self.mode
            M.Btn("", self.ui, (x, 0.27), (w, 0.16), color="#0b2a3a" if sel else "#0d1529",
                  border=UI["cyan"] if sel else "#26324a", on_click=lambda m=mid: self._set_mode(m))
            M.label(md["name"], self.ui, (x - w / 2 + 0.015, 0.33), 1.05, UI["text"], bold=True, z=-0.05)
            M.label(f"Птиц: {md['players']}" if mid != "waves" else "Волны врагов", self.ui, (x + w / 2 - 0.015, 0.33),
                    0.65, UI["amber"], origin=(0.5, 0.5), z=-0.05)
            M.label(wrap(md["desc"], 46), self.ui, (x - w / 2 + 0.015, 0.295), 0.62, UI["text_dim"], z=-0.05)
        M.label("КАРТА", self.ui, (x0, 0.15), 1.0, UI["cyan"], bold=True)
        maps = D.maps_for_mode(self.mode)
        n = len(D.MAP_ORDER)
        w2 = (a - 0.1 - 0.01 * (n - 1)) / n
        for i, mp in enumerate(D.MAP_ORDER):
            m = D.MAPS[mp]
            x = x0 + w2 / 2 + i * (w2 + 0.01)
            ok = mp in maps
            sel = mp == self.map
            b = M.Btn("", self.ui, (x, 0.02), (w2, 0.22), color="#0d1529", border=UI["cyan"] if sel else "#26324a",
                      on_click=lambda mp=mp: self._set_map(mp), disabled=not ok)
            Entity(parent=self.ui, model=M.gradient_mesh(w2 - 0.012, 0.08, m["sky_top"], m["sky_bottom"], horizontal=False),
                   position=(x, 0.075, -0.05))
            M.ui_rect(self.ui, (x, 0.03), (w2 - 0.012, 0.012), m["ground"], 1.0, 0.0, z=-0.05)
            M.label(m["name"], self.ui, (x, 0.005), 0.72, UI["text"] if ok else UI["text_mute"], origin=(0, 0.5),
                    z=-0.05, bold=True)
            M.label(wrap(m["desc"], 30), self.ui, (x, -0.025), 0.5, UI["text_dim"] if ok else UI["text_mute"],
                    origin=(0, 0.5), z=-0.05)
            if not ok:
                txt = "только 5×5" if mp == "mirage" else "не для 5×5"
                M.label(txt, self.ui, (x, 0.075), 0.7, UI["red"], origin=(0, 0), z=-0.06, bold=True)
        M.label("СЛОЖНОСТЬ", self.ui, (x0, -0.15), 1.0, UI["cyan"], bold=True)
        opts = [(k, D.DIFFICULTIES[k]["name"]) for k in D.DIFF_ORDER]
        cols = {k: D.DIFFICULTIES[k]["color"] for k in D.DIFF_ORDER}
        M.Segmented(opts, self.ui, (x0, -0.21), 0.6, 0.055, self.diff, self._set_diff, cols, text_scale=0.95)
        d = D.DIFFICULTIES[self.diff]
        M.label(f"Боты: HP x{d['bot_hp']:.2f}, урон x{d['bot_dmg']:.2f} · награды x{d['reward']:.1f}", self.ui,
                (x0, -0.26), 0.7, UI["text_dim"])
        # птица игрока
        bid = s.selected
        st = s.bird(bid)
        P = M.Panel(self.ui, (a / 2 - 0.33, -0.27), (0.6, 0.27), alpha=0.9, border=UI["cyan"])
        Entity(parent=P, model="quad", texture=g.preview(bid, st["evolved"]), scale=0.17, x=-0.2, y=0.02, z=-0.01)
        M.label(D.bird_display_name(bid, st["evolved"]), P, (-0.1, 0.095), 1.2, UI["text"], bold=True)
        cls = D.CLASSES[D.get_bird(bid)["cls"]]
        M.label(cls["name"], P, (-0.1, 0.058), 0.75, cls["color"])
        M.StarRow(P, (-0.1, 0.025), st["stars"], 6, 0.02, 0.003, color_on=D.STARS[st["stars"]]["color"])
        M.label(f"Ур. {st['level']}", P, (0.06, 0.025), 0.75, UI["text_dim"], origin=(-0.5, 0))
        unl = sum(1 for i in range(6) if D.slot_unlocked(i, st["stars"]))
        M.label(f"Слотов способностей: {unl}/6", P, (-0.1, -0.01), 0.65, UI["text_dim"])
        M.Btn("Сменить птицу", P, (-0.2, -0.09), (0.17, 0.045), text_scale=0.7, on_click=lambda: g.goto("hangar"))
        M.Btn("В БОЙ", P, (0.11, -0.085), (0.32, 0.075), color="#0b3b4a", accent=UI["cyan"], bold=True,
              text_scale=1.5, on_click=self._go)
        ctl = M.Panel(self.ui, (x0 + 0.4, -0.39), (0.8, 0.13), alpha=0.7)
        M.label("УПРАВЛЕНИЕ", ctl, (-0.385, 0.052), 0.62, UI["cyan"], bold=True)
        for i, (k, v) in enumerate(D.CONTROLS):
            cx = -0.385 + (i % 3) * 0.265
            cy = 0.018 - (i // 3) * 0.03
            M.label(k, ctl, (cx, cy), 0.52, UI["text"], bold=True)
            M.label(v.split(" (")[0].split(" / ")[0], ctl, (cx + 0.085, cy), 0.5, UI["text_dim"])

    def _set_mode(self, m):
        self.mode = m
        self._fix_map()
        self._build()

    def _set_map(self, mp):
        if mp in D.maps_for_mode(self.mode):
            self.map = mp
            self._build()

    def _set_diff(self, d):
        self.diff = d
        self._build()

    def _go(self):
        self.game.save.set_last(mode=self.mode, map_id=self.map, difficulty=self.diff)
        self.game.start_battle(self.mode, self.map, self.diff)

    def update(self, dt):
        pass

    def input(self, key):
        if key == "escape":
            self.game.goto("menu")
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
        M.label(result["title"], self.root, (x0, 0.42), 3.0, UI["green"] if won else UI["red"], bold=True)
        M.label(result["sub"], self.root, (x0, 0.33), 1.0, UI["text_dim"])
        md = D.MODES[result["mode"]]
        M.label(f"{md['name']} · {D.MAPS[result['map']]['name']} · {D.DIFFICULTIES[result['difficulty']]['name']}",
                self.root, (x0, 0.29), 0.8, UI["text_mute"])
        # статистика
        stats = []
        if result["mode"] == "br":
            stats.append(("Место", f"#{result['place']} / {result['total']}"))
        if result["mode"] == "waves":
            stats.append(("Волн отбито", str(result["wave"])))
        stats += [("Сбито", str(result["kills"])), ("Урон", D.fmt_int(result["damage"])),
                  ("Время", D.fmt_time(result["duration"]))]
        for i, (n, v) in enumerate(stats):
            x = x0 + 0.005 + i * 0.19
            M.label(v, self.root, (x, 0.22), 1.4, UI["text"], bold=True)
            M.label(n, self.root, (x, 0.17), 0.72, UI["text_dim"])
        # награды
        rw = result["rewards"]
        P = M.Panel(self.root, (x0 + 0.3, -0.03), (0.6, 0.3), alpha=0.88)
        M.label("НАГРАДЫ", P, (-0.28, 0.125), 0.85, UI["amber"], bold=True)
        y = 0.09
        for name, val in rw["breakdown"][:6]:
            M.label(name, P, (-0.28, y), 0.72, UI["text_dim"])
            M.label(f"+{val}" if isinstance(val, (int, float)) else str(val), P, (0.0, y), 0.72, UI["text"],
                    origin=(0.5, 0.5))
            y -= 0.028
        tx = 0.06
        for n, v, c in (("Перья", rw["feathers"], UI["amber"]), ("Опыт птицы", rw["xp"], UI["xp"]),
                        ("SP", rw["sp"], UI["violet"])):
            M.label(f"+{D.fmt_int(v)}", P, (tx + 0.21, 0.08 - ["Перья", "Опыт птицы", "SP"].index(n) * 0.065), 1.4, c,
                    origin=(0.5, 0.5), bold=True)
            M.label(n, P, (tx + 0.21, 0.045 - ["Перья", "Опыт птицы", "SP"].index(n) * 0.065), 0.65, UI["text_dim"],
                    origin=(0.5, 0.5))
        # прогресс птицы
        cap = D.level_cap(st["stars"])
        M.label(f"{D.bird_display_name(bid, st['evolved'])}: ур. {st['level']} / {cap}", self.root, (x0, -0.22), 0.9,
                UI["text"], bold=True)
        if st["level"] < cap:
            cost = D.level_cost(st["level"])
            self.xp_bar = M.Bar(self.root, (x0 + 0.3, -0.255), (0.6, 0.014), UI["xp"], value=0)
            self.xp_target = D.clamp(st["xp"] / cost, 0, 1)
            M.label(f"{int(st['xp'])} / {cost}", self.root, (x0 + 0.6, -0.22), 0.7, UI["text_dim"], origin=(0.5, 0.5))
        else:
            self.xp_bar = None
            M.label(D.MAX_LEVEL_TEXT if st["level"] >= D.MAX_LEVEL else "Кап уровня — нужна новая звезда", self.root,
                    (x0 + 0.6, -0.22), 0.7, UI["amber"], origin=(0.5, 0.5))
        # советы
        hints = list(result.get("hints", []))
        hints.insert(0, s.next_hint(bid))
        y = -0.3
        for h in hints[:3]:
            M.label("· " + M.T(h), self.root, (x0, y), 0.72, UI["cyan"])
            y -= 0.03
        # кнопки
        M.Btn("ЕЩЁ РАЗ", self.root, (x0 + 0.1, -0.44), (0.19, 0.06), color="#0b3b4a", accent=UI["cyan"], bold=True,
              on_click=lambda: game.start_battle(result["mode"], result["map"], result["difficulty"]))
        M.Btn("В АНГАР", self.root, (x0 + 0.3, -0.44), (0.19, 0.06), on_click=lambda: game.goto("hangar"))
        ready = s.upgrade_ready(bid)
        M.Btn("ПРОКАЧКА" + (" (!)" if ready else ""), self.root, (x0 + 0.5, -0.44), (0.19, 0.06), accent=UI["amber"],
              on_click=lambda: game.goto("hangar", open_upgrade=True))
        self.t = 0.0
        game.audio.play("coin", 0.8)

    def update(self, dt):
        self.t += dt
        if self.xp_bar is not None:
            self.xp_bar.set(self.xp_target * smooth(self.t / 1.2))

    def input(self, key):
        if key == "escape":
            self.game.goto("menu")

    def destroy(self):
        destroy(self.root)


# ═══════════════════════════════════════════════════════════════════════════
#  НАСТРОЙКИ
# ═══════════════════════════════════════════════════════════════════════════

class SettingsScreen:
    def __init__(self, game):
        self.game = game
        s = game.save
        self.root = Entity(parent=camera.ui)
        game.stage.activate(orbit=False, offset=0.0)
        fullscreen_rect(self.root, UI["bg"], 0.8, z=0.1)
        self.top = TopBar(game, self.root, "НАСТРОЙКИ", back=lambda: game.goto("menu"))
        st = s.settings
        P = M.Panel(self.root, (-0.3, -0.03), (0.66, 0.8), alpha=0.9)
        P.bg.collider = "box"
        M.label("ЗВУК", P, (-0.3, 0.36), 0.95, UI["cyan"], bold=True)
        sl = [("Общая громкость", "master", 0, 1, None), ("Музыка", "music", 0, 1, None), ("Звуки", "sfx", 0, 1, None)]
        y = 0.29
        for name, key, lo, hi, fmt in sl:
            M.UISlider(name, P, (-0.28, y), 0.56, st[key], lo, hi, on_change=lambda v, k=key: game.set_setting(k, v))
            y -= 0.075
        M.label("УПРАВЛЕНИЕ", P, (-0.3, y + 0.01), 0.95, UI["cyan"], bold=True)
        y -= 0.06
        M.UISlider("Чувствительность мыши", P, (-0.28, y), 0.56, st["sensitivity"], 0.2, 3.0,
                   on_change=lambda v: game.set_setting("sensitivity", v), fmt=lambda v: f"{v:.2f}")
        y -= 0.075
        M.UISlider("Тряска камеры", P, (-0.28, y), 0.56, st["camera_shake"], 0, 1,
                   on_change=lambda v: game.set_setting("camera_shake", v))
        y -= 0.07
        M.label("ГРАФИКА", P, (-0.3, y + 0.01), 0.95, UI["cyan"], bold=True)
        y -= 0.05
        opts = [(k, D.QUALITY_PRESETS[k]["name"]) for k in D.QUALITY_ORDER]
        M.Segmented(opts, P, (-0.3, y), 0.6, 0.048, st["quality"], lambda v: game.set_setting("quality", v),
                    text_scale=0.85)
        y -= 0.07
        self.toggles = {}
        for i, (key, name) in enumerate((("show_fps", "Счётчик FPS"), ("invert_y", "Инверсия мыши Y"),
                                         ("hitboxes", "Показывать хитбоксы"), ("fullscreen", "Полный экран"))):
            x = -0.15 + (i % 2) * 0.31
            yy = y - (i // 2) * 0.055
            b = M.Btn("", P, (x, yy), (0.3, 0.045), text_scale=0.68, on_click=lambda k=key: self._toggle(k))
            self.toggles[key] = (b, name)
        self._refresh_toggles()
        # справа: управление и сброс
        R = M.Panel(self.root, (0.4, 0.06), (0.62, 0.62), alpha=0.9)
        M.label("КЛАВИШИ", R, (-0.29, 0.28), 0.95, UI["cyan"], bold=True)
        for i, (k, v) in enumerate(D.CONTROLS):
            yy = 0.23 - i * 0.042
            M.Chip(k, R, (-0.29, yy), UI["panel_hi"], UI["text"], h=0.03, scale=0.62, bold=True)
            M.label(v, R, (-0.06, yy), 0.72, UI["text_dim"], origin=(-0.5, 0))
        Z = M.Panel(self.root, (0.4, -0.35), (0.62, 0.16), alpha=0.9, border=UI["red"])
        M.label("Опасная зона", Z, (-0.29, 0.05), 0.9, UI["red"], bold=True)
        M.label("Удалить весь прогресс: птиц, перья, предметы и статистику.", Z, (-0.29, 0.015), 0.65, UI["text_dim"])
        M.Btn("СБРОСИТЬ ПРОГРЕСС", Z, (0, -0.045), (0.34, 0.05), color="#2a0f1a", accent=UI["red"],
              on_click=self._reset)

    def _toggle(self, key):
        v = not bool(self.game.save.settings.get(key))
        self.game.set_setting(key, v)
        self._refresh_toggles()

    def _refresh_toggles(self):
        st = self.game.save.settings
        for key, (b, name) in self.toggles.items():
            on = bool(st.get(key))
            b.set_text(f"{name}: {'ВКЛ' if on else 'ВЫКЛ'}")
            b.set_border(UI["green"] if on else UI["border"], 0.9)

    def _reset(self):
        def step2():
            self.game.modal("Точно-точно?", "Это последнее предупреждение. Сохранение будет стёрто без возврата.",
                            on_yes=self.game.reset_progress, yes="СТЕРЕТЬ", danger=True)
        self.game.modal("Сбросить прогресс?", "Все птицы, перья, предметы и статистика будут удалены. "
                                              "Настройки останутся.", on_yes=step2, yes="СБРОСИТЬ", danger=True)

    def update(self, dt):
        pass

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
        P = M.Panel(self.root, (0, 0), (0.72, 0.54), alpha=0.97, border=UI["magenta"])
        M.label("АДМИН-ПАНЕЛЬ", P, (0, 0.25), 1.5, UI["magenta"], origin=(0, 0.5), bold=True)
        M.label("Секретный жест принят. Для тестов и баловства.", P, (0, 0.19), 0.75, UI["text_dim"], origin=(0, 0.5))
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
        ]
        for i, (name, fn) in enumerate(acts):
            x = -0.17 + (i % 2) * 0.34
            y = 0.11 - (i // 2) * 0.07
            M.Btn(name, P, (x, y), (0.32, 0.06), text_scale=0.8, accent=UI["magenta"],
                  on_click=lambda fn=fn, name=name: self._do(fn, name))
        M.Btn("ЗАКРЫТЬ", P, (0, -0.215), (0.3, 0.055), on_click=game.close_admin, bold=True)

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
