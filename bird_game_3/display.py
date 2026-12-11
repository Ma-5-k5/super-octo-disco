# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.10 — display.py
Окно без сюрпризов.

Почему это отдельный модуль: в Ursina объект `window` сам является
WindowProperties и хранит размер, позицию, рамку и иконку на момент запуска.
Сеттеры `mouse.locked` / `mouse.visible` каждый раз переотправляют ВЕСЬ этот
объект в Panda3D — и окно выпадает из полноэкранного режима и прыгает в
старую позицию при каждом переключении экранов. Здесь:
  • курсор меняется отдельным WindowProperties (только курсор и режим мыши);
  • устаревшие поля `window` очищаются, чтобы чужие переотправки были безвредны;
  • режимы окна: оконный / без рамки / полный экран;
  • своя иконка (генерируется PIL, без внешних файлов);
  • лёгкий обработчик смены пропорций вместо штатного (тот перебирает все
    сущности сцены на каждое событие и тормозит при растягивании окна);
  • v3.10: destroy() удаляет ВСЁ поддерево — штатный убирал из списка сцены
    только корень, а кнопки/надписи экрана оставались в нём навсегда
    (+900 «мёртвых» сущностей за круг по меню — отсюда нарастающие лаги).
"""

import os
import sys

from panda3d.core import WindowProperties, Filename, loadPrcFileData, ClockObject, AntialiasAttrib
from ursina import window, mouse, camera, application, Vec3

WINDOW_MODES = [("windowed", "Оконный"), ("borderless", "Без рамки"), ("fullscreen", "Полный экран")]

_cursor = {"locked": None}
_resize_cb = {"fn": None}


def _win():
    b = application.base
    return getattr(b, "win", None) if b else None


# ── иконка ────────────────────────────────────────────────────────────────
def make_icon(game_dir):
    """Нарисовать иконку (голова голубя на тёмном фоне). Возвращает путь или None."""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return None
    ext = ".ico" if sys.platform.startswith("win") else ".png"
    path = os.path.join(game_dir, "icon" + ext)
    if os.path.exists(path):
        return path
    S = 256
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([8, 8, S - 8, S - 8], radius=54, fill=(7, 9, 18, 255), outline=(34, 211, 238, 255), width=10)
    d.ellipse([52, 58, 204, 210], fill=(120, 132, 160, 255))           # голова
    d.ellipse([68, 150, 188, 214], fill=(56, 178, 150, 255))           # переливчатая шея
    d.ellipse([118, 92, 160, 134], fill=(244, 244, 238, 255))          # глаз
    d.ellipse([132, 102, 152, 124], fill=(18, 18, 24, 255))
    d.polygon([(186, 118), (236, 136), (186, 152)], fill=(251, 191, 36, 255))  # клюв
    d.polygon([(110, 84), (170, 92), (164, 80)], fill=(20, 20, 26, 255))       # бровь
    d.text((30, 196), "3", fill=(34, 211, 238, 255))
    try:
        if ext == ".ico":
            img.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
        else:
            img.save(path)
        return path
    except Exception:
        return None


def panda_path(p):
    if not p:
        return None
    try:
        return Filename.fromOsSpecific(os.path.abspath(p)).getFullpath()
    except Exception:
        return p


# ── очистка устаревших свойств ───────────────────────────────────────────
def scrub():
    """Убрать из ursina.window всё, кроме курсора: тогда requestProperties(window)
    из недр Ursina больше не трогает размер, позицию, рамку и иконку."""
    for fn in ("clearSize", "clearOrigin", "clearFullscreen", "clearUndecorated", "clearIconFilename",
               "clearTitle", "clearFixedSize", "clearForeground", "clearMinimized", "clearOpen", "clearZOrder",
               "clearParentWindow"):
        f = getattr(window, fn, None)
        if f:
            try:
                f()
            except Exception:
                pass


# ── курсор ────────────────────────────────────────────────────────────────
def set_cursor(locked, force=False):
    """Захватить/отпустить мышь, не задевая остальные свойства окна."""
    locked = bool(locked)
    mouse._locked = locked
    mouse._visible = not locked
    mouse._locked_mouse_last_frame = True
    if _cursor["locked"] == locked and not force:
        return
    _cursor["locked"] = locked
    win = _win()
    if win is None:
        return
    wp = WindowProperties()
    wp.setCursorHidden(locked)
    wp.setMouseMode(WindowProperties.M_confined if locked else WindowProperties.M_absolute)
    win.requestProperties(wp)


def cursor_locked():
    return bool(_cursor["locked"])


# ── режим окна ────────────────────────────────────────────────────────────
def monitor_rect():
    m = getattr(window, "main_monitor", None)
    if m is not None:
        return int(m.x), int(m.y), int(m.width), int(m.height)
    try:
        pipe = application.base.pipe
        w, h = pipe.getDisplayWidth(), pipe.getDisplayHeight()
        if w > 0 and h > 0:
            return 0, 0, int(w), int(h)
    except Exception:
        pass
    return 0, 0, 1920, 1080


def windowed_size(settings):
    mx, my, mw, mh = monitor_rect()
    ws = settings.get("window_size") if settings else None
    if isinstance(ws, (list, tuple)) and len(ws) == 2:
        w, h = int(ws[0]), int(ws[1])
    else:
        w, h = int(mw * 0.75), int(mh * 0.75)
    w = max(800, min(w, mw))
    h = max(480, min(h, mh))
    return w, h


def apply_window_mode(mode, settings=None):
    win = _win()
    if win is None:
        return
    mx, my, mw, mh = monitor_rect()
    wp = WindowProperties()
    if mode == "fullscreen":
        wp.setFullscreen(True)
        wp.setUndecorated(False)
        wp.setSize(mw, mh)
    elif mode == "borderless":
        wp.setFullscreen(False)
        wp.setUndecorated(True)
        wp.setOrigin(mx, my)
        wp.setSize(mw, mh)
    else:
        w, h = windowed_size(settings)
        wp.setFullscreen(False)
        wp.setUndecorated(False)
        wp.setSize(w, h)
        wp.setOrigin(mx + (mw - w) // 2, my + max(0, (mh - h) // 2))
    win.requestProperties(wp)
    scrub()


def startup_kwargs(settings, icon_path):
    """Аргументы для Ursina(): окно сразу нужного размера, чтобы не мигало."""
    mode = settings.get("window_mode", "windowed")
    kw = {"borderless": False, "fullscreen": False, "icon": panda_path(icon_path) or ""}
    try:
        from screeninfo import get_monitors
        mons = get_monitors()
        main = next((m for m in mons if m.is_primary), mons[0]) if mons else None
    except Exception:
        main = None
    if mode == "windowed":
        ws = settings.get("window_size")
        if isinstance(ws, (list, tuple)) and len(ws) == 2:
            kw["size"] = (int(ws[0]), int(ws[1]))
        elif main is not None:
            kw["size"] = (int(main.width * 0.75), int(main.height * 0.75))
        else:
            kw["size"] = (1280, 720)
    elif main is not None:
        kw["size"] = (int(main.width), int(main.height))
        kw["borderless"] = True
    return kw


# ── параметры движка ──────────────────────────────────────────────────
def engine_prefs(settings):
    """До создания окна: сглаживание (MSAA) и пара настроек Panda3D."""
    msaa = int(settings.get("gfx_msaa", 0) or 0)
    if msaa > 0:
        loadPrcFileData("", "framebuffer-multisample 1")
        loadPrcFileData("", f"multisamples {msaa}")
    loadPrcFileData("", "sync-video #t" if settings.get("gfx_vsync", True) else "sync-video #f")
    # сборка мусора состояний рендера — порциями, а не целиком каждый кадр
    loadPrcFileData("", "garbage-collect-states-rate 0.25")


def enable_msaa(settings):
    try:
        on = int(settings.get("gfx_msaa", 0) or 0) > 0
        application.base.render.setAntialias(AntialiasAttrib.MMultisample if on else AntialiasAttrib.MNone)
    except Exception:
        pass


def apply_fps_limit(fps):
    try:
        clock = ClockObject.getGlobalClock()
        fps = int(fps or 0)
        if fps > 0:
            clock.setMode(ClockObject.MLimited)
            clock.setFrameRate(fps)
        else:
            clock.setMode(ClockObject.MNormal)
    except Exception:
        pass


# ── ресайз ────────────────────────────────────────────────────────────────
def _on_aspect():
    ar = window.aspect_ratio
    try:
        camera.ui_lens.set_film_size(camera._ui_size * 0.5 * ar, camera._ui_size * 0.5)
    except Exception:
        pass
    try:
        camera.set_shader_input("window_size", [int(e) for e in application.base.win.getSize()])
    except Exception:
        pass
    try:
        RENDER_SCALER.resize()
    except Exception:
        pass
    fn = _resize_cb["fn"]
    if fn:
        fn(ar)


def install_resize_hook(callback):
    """Заменить тяжёлый штатный обработчик Ursina на свой."""
    _resize_cb["fn"] = callback
    b = application.base
    if b is None:
        return
    try:
        b.ignore("aspectRatioChanged")
    except Exception:
        pass
    b.accept("aspectRatioChanged", _on_aspect)


def current_size():
    win = _win()
    try:
        return int(win.getXSize()), int(win.getYSize())
    except Exception:
        return 1280, 720


def is_minimized():
    win = _win()
    try:
        return bool(win.getProperties().getMinimized())
    except Exception:
        return False


# ── быстрый кадр ─────────────────────────────────────────────────────────
# Штатный цикл Ursina каждый кадр обходит ВСЕ сущности сцены (в бою их ~1500:
# надписи, полоски, точки миникарты…), для каждой поднимается по цепочке
# родителей и переотправляет в шейдер позицию камеры. Здесь обходим только
# тех, у кого действительно есть update(), а позицию камеры для тумана UI не
# шлём вовсе (туман Ursina у нас выключен — работает свой шейдер мира).
_upd_cache = {}


def _has_update(e):
    cls = e.__class__
    v = _upd_cache.get(cls)
    if v is None:
        v = callable(getattr(cls, "update", None))
        _upd_cache[cls] = v
    return v or ("update" in e.__dict__) or bool(e.scripts)


def _mouse_update():
    """Мышь: в меню — штатно (наведение на кнопки); в бою, когда курсор захвачен,
    нужна только скорость — без луча-пикера по всей сцене и перебора сущностей."""
    m = mouse
    if not _cursor["locked"]:
        m.update()
        return
    if application.window_type != "onscreen":
        return
    if not m.enabled or not m._mouse_watcher.has_mouse() or m._locked_mouse_last_frame:
        m.velocity = Vec3(0, 0, 0)
        m._locked_mouse_last_frame = False
        return
    m.moving = m.x + m.y != m.prev_x + m.prev_y
    if m.moving:
        m.velocity = m.position
        m.position = (0, 0)
    else:
        m.velocity = Vec3(0, 0, 0)
    m.prev_x = m.x
    m.prev_y = m.y


def install_fast_loop(app):
    from ursina import scene
    from ursina import time as utime
    from ursina.audio import _audio_manager
    try:
        from ursina.shaders.unlit_with_fog_shader import unlit_with_fog_shader
        unlit_with_fog_shader.continuous_input.clear()
    except Exception:
        pass
    # мир игры не кликается мышью (свои лучи и коллизии) — пикер только по интерфейсу
    mouse.traverse_target = None
    clock = ClockObject.getGlobalClock()
    cache = {"key": None, "list": [], "n": 0}

    def _fast_update(task=None):
        if application.calculate_dt:
            utime.dt_unscaled = clock.getDt()
            utime.dt = utime.dt_unscaled * application.time_scale
        _mouse_update()
        for seq in application.sequences:
            seq.update()
        marked = scene._entities_marked_for_removal
        if marked:
            ms = set(id(e) for e in marked)
            scene.entities = [e for e in scene.entities if id(e) not in ms]
            marked.clear()
        paused = application.paused
        # список «у кого есть update()» пересобирается, только когда меняется состав сцены
        # (новые сущности добавляются в конец списка) и на всякий случай раз в 30 кадров
        ents = scene.entities
        key = (id(ents), len(ents), id(ents[-1]) if ents else 0)
        cache["n"] += 1
        if key != cache["key"] or cache["n"] >= 30:
            cache["key"] = key
            cache["n"] = 0
            cache["list"] = [e for e in ents if _has_update(e)]
        for e in list(cache["list"]):
            if not e or not e.enabled or e.ignore:
                continue
            if paused and e.ignore_paused is False:
                continue
            if e.has_disabled_ancestor():
                continue
            up = getattr(e, "update", None)
            if callable(up):
                up()
            if not e:
                continue
            for script in e.scripts:
                if script.enabled and callable(getattr(script, "update", None)):
                    script.update()
        _audio_manager.update()
        return task.cont if task is not None else None

    try:
        app.taskMgr.remove(app._update_task)
    except Exception:
        return False
    app._update_task = app.taskMgr.add(_fast_update, "update")
    return True


# ── удаление поддерева ────────────────────────────────────────────────────
def _cleanup_entity(e, scene):
    """То же, что делает штатный _destroy для одной сущности, но без
    removeNode() (узел уходит вместе с корнем) и без поиска по списку."""
    for anim in list(getattr(e, "animations", None) or ()):
        try:
            if anim:
                anim.kill()
        except Exception:
            pass
    try:
        if e in scene.collidables:
            scene.collidables.discard(e)
    except Exception:
        pass
    try:
        if hasattr(e, "clip") and hasattr(e, "stop"):
            e.stop(False)
    except Exception:
        pass
    od = getattr(e, "on_destroy", None)
    if callable(od):
        try:
            od()
        except Exception:
            pass
    oc = getattr(e, "_on_click", None)
    if oc is not None:
        from ursina.sequence import Sequence
        if isinstance(oc, Sequence):
            try:
                oc.kill()
            except Exception:
                pass
    try:
        if e.hasPythonTag("Entity"):
            e.clearPythonTag("Entity")
    except Exception:
        pass
    inst = getattr(e.__class__, "instances", None)
    if isinstance(inst, list):
        try:
            inst.remove(e)
        except ValueError:
            pass


def install_tree_destroy():
    import importlib
    # ursina/__init__ затеняет подмодуль функцией destroy — берём сам модуль
    UD = sys.modules.get("ursina.destroy") or importlib.import_module("ursina.destroy")
    from ursina import scene
    if getattr(UD, "_bg3_tree", False):
        return
    orig = UD._destroy

    def _destroy_tree(entity, force_destroy=False):
        try:
            if entity.eternal and not force_destroy:
                return
        except Exception:
            return
        subs = []
        try:
            found = entity.findAllMatches("**")
            for i in range(found.getNumPaths()):
                n = found.getPath(i)
                if n.hasPythonTag("Entity"):
                    sub = n.getPythonTag("Entity")
                    if sub is not None and sub is not entity:
                        subs.append(sub)
        except Exception:
            subs = []
        if subs:
            marked = scene._entities_marked_for_removal
            for sub in subs:
                try:
                    if sub.eternal and not force_destroy:
                        continue
                except Exception:
                    pass
                _cleanup_entity(sub, scene)
                for lc in list(getattr(sub, "loose_children", None) or ()):
                    try:
                        _destroy_tree(lc, force_destroy)
                    except Exception:
                        pass
                tip = getattr(sub, "tooltip", None)
                if tip is not None:
                    try:
                        _destroy_tree(tip, force_destroy)
                    except Exception:
                        pass
                marked.append(sub)
        orig(entity, force_destroy)

    UD._destroy = _destroy_tree
    UD._bg3_tree = True


# ── масштаб рендера ───────────────────────────────────────────────────────
class RenderScaler:
    """
    3D-сцена рисуется в буфер меньшего разрешения (50–99% от окна) и
    растягивается на экран; интерфейс остаётся в полном разрешении.
    На слабых видеокартах это главный рычаг: 70% = вдвое меньше пикселей.
    """

    def __init__(self):
        self.scale = 1.0
        self.buf = None
        self.tex = None
        self.card = None
        self.dr = None

    def active(self):
        return self.buf is not None

    def apply(self, scale):
        try:
            scale = float(scale)
        except (TypeError, ValueError):
            scale = 1.0
        scale = max(0.5, min(1.0, scale))
        self.scale = scale
        if scale >= 0.995:
            self._disable()
            return
        if self.buf is None:
            if not self._enable():
                self._disable()
                return
        self.resize()

    def _size(self):
        w, h = current_size()
        return max(64, int(w * self.scale)), max(64, int(h * self.scale))

    def _enable(self):
        from panda3d.core import (FrameBufferProperties, GraphicsPipe, GraphicsOutput, Texture,
                                  SamplerState)
        from ursina import Entity
        b = application.base
        win = _win()
        if b is None or win is None:
            return False
        bw, bh = self._size()
        fbp = FrameBufferProperties()
        fbp.setRgbColor(True)
        fbp.setRgbaBits(8, 8, 8, 0)
        fbp.setDepthBits(24)
        props = WindowProperties.size(bw, bh)
        flags = GraphicsPipe.BF_refuse_window | GraphicsPipe.BF_resizeable
        try:
            buf = b.graphicsEngine.makeOutput(b.pipe, "bg3_scene", -10, fbp, props, flags, win.getGsg(), win)
        except Exception:
            buf = None
        if buf is None:
            return False
        tex = Texture("bg3_scene_tex")
        tex.setMinfilter(SamplerState.FT_linear)
        tex.setMagfilter(SamplerState.FT_linear)
        tex.setWrapU(SamplerState.WM_clamp)
        tex.setWrapV(SamplerState.WM_clamp)
        buf.addRenderTexture(tex, GraphicsOutput.RTM_bind_or_copy)
        buf.setClearColorActive(True)
        buf.setClearColor(win.getClearColor())
        buf.setClearDepthActive(True)
        dr = buf.makeDisplayRegion()
        dr.setCamera(b.cam)
        self.buf, self.tex, self.dr = buf, tex, dr
        try:
            camera.display_region.setActive(False)
        except Exception:
            pass
        card = Entity(parent=camera.ui, model="quad", z=900, eternal=True, add_to_scene_entities=False)
        card.setTexture(tex, 10)
        card.setBin("background", -100)
        card.setDepthTest(False)
        card.setDepthWrite(False)
        card.setLightOff(10)
        self.card = card
        return True

    def resize(self):
        if self.buf is None:
            return
        bw, bh = self._size()
        try:
            if self.buf.getXSize() != bw or self.buf.getYSize() != bh:
                self.buf.setSize(bw, bh)
        except Exception:
            pass
        try:
            self.buf.setClearColor(_win().getClearColor())
        except Exception:
            pass
        from panda3d.core import TextureStage
        if self.card is not None:
            self.card.scale = (window.aspect_ratio, 1, 1)
            try:
                sx, sy = self.tex.getTexScale()
                if sx > 0 and sy > 0 and (sx < 0.999 or sy < 0.999):
                    self.card.setTexScale(TextureStage.getDefault(), sx, sy)
            except Exception:
                pass

    def _disable(self):
        try:
            camera.display_region.setActive(True)
        except Exception:
            pass
        if self.card is not None:
            try:
                self.card.removeNode()
            except Exception:
                pass
            self.card = None
        if self.buf is not None:
            try:
                self.buf.clearRenderTextures()
                application.base.graphicsEngine.removeWindow(self.buf)
            except Exception:
                pass
        self.buf = self.tex = self.dr = None


RENDER_SCALER = RenderScaler()
