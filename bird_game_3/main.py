# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.8 — main.py
Точка входа: окно Ursina, загрузка (генерация звука, превью птиц),
переключение экранов, запуск/завершение боя, тосты, модалки, автосейв.

Запуск:  python main.py
"""

import os
import sys
import atexit
import traceback

GAME_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(GAME_DIR)
if GAME_DIR not in sys.path:
    sys.path.insert(0, GAME_DIR)

from ursina import Ursina, Entity, window, camera, application, mouse, Texture, destroy, time as utime  # noqa: E402

import data as D  # noqa: E402
from save import SaveManager  # noqa: E402
import audio as A  # noqa: E402
import models as M  # noqa: E402
import ui as U  # noqa: E402

UI = D.UI


class Runner(Entity):
    """Прокидывает update/input в контроллер игры."""

    def __init__(self, game):
        super().__init__(eternal=True)
        self.game = game

    def update(self):
        try:
            self.game.update(min(utime.dt, 0.1))
        except Exception:
            self.game.crash(traceback.format_exc())

    def input(self, key):
        try:
            self.game.input(key)
        except Exception:
            self.game.crash(traceback.format_exc())


class Game:
    def __init__(self):
        self.save = SaveManager(os.path.join(GAME_DIR, "save.json"))
        st = self.save.settings
        self.app = Ursina(title=f"{D.GAME_TITLE} {D.VERSION_FULL}", development_mode=False,
                          fullscreen=bool(st.get("fullscreen")), size=None if st.get("fullscreen") else (1280, 720),
                          vsync=True, show_ursina_splash=False, borderless=False)
        window.color = M.col(UI["bg"])
        try:
            window.exit_button.enabled = False
            window.entity_counter.enabled = False
            window.collider_counter.enabled = False
            window.cog_button.enabled = False
        except Exception:
            pass
        window.fps_counter.enabled = bool(st.get("show_fps"))
        M.setup_fonts()
        self.audio = A.AudioManager(st)
        M.Btn.click_sound = lambda name: self.audio.play(name, 0.55)
        M.Btn.hover_sound = lambda: self.audio.play("hover", 0.18, min_gap=0.06)
        self.stage = None
        self.screen = None
        self.screen_name = None
        self.screen_kw = {}
        self.battle = None
        self.pending_end = None
        self.modals = []
        self.admin = None
        self.toasts = []
        self.toast_root = Entity(parent=camera.ui, z=-0.85, eternal=True)
        self.previews = {}
        self.renderer = None
        self.boot = None
        self.loading = None
        self.crashed = False
        self.runner = Runner(self)
        atexit.register(self._atexit)
        self._start_boot()

    # ── загрузка ─────────────────────────────────────────────────────────
    def _start_boot(self):
        self.loading = U.LoadingScreen("ЗАГРУЗКА", subtitle="")
        self.boot = self._boot_steps()

    def _boot_steps(self):
        """Генератор шагов загрузки: по шагу за кадр, чтобы экран обновлялся."""
        if self.save.load_error:
            self._boot_toast = ("Сохранение повреждено — загружена резервная копия", UI["amber"])
        if A.needs_generation():
            self.loading.set(0.0, "Синтез музыки и звуков (первый запуск)")
            yield
            try:
                for frac, lbl in A.generate_all():
                    self.loading.set(frac * 0.7, lbl)
                    yield
            except Exception:
                traceback.print_exc()
        self.loading.set(0.72, "Загрузка звука")
        yield
        self.audio.load()
        self.loading.set(0.75, "Сцена ангара")
        yield
        self.stage = U.Stage(self)
        self.stage.deactivate()
        # превью птиц для карточек
        jobs = [(b, False) for b in D.BIRD_ORDER] + [(b, True) for b in D.EVOLVABLE]
        try:
            self.renderer = M.PreviewRenderer(256)
        except Exception:
            traceback.print_exc()
            self.renderer = None
        for i, (bid, evo) in enumerate(jobs):
            self.loading.set(0.75 + 0.25 * i / len(jobs), f"Портреты птиц: {D.bird_display_name(bid, evo)}")
            self._render_preview(bid, evo)
            yield
        if self.renderer is not None:
            self.renderer.close()
            self.renderer = None
        self.loading.set(1.0, "Готово")
        yield

    def _render_preview(self, bid, evo):
        img = None
        if self.renderer is not None and self.renderer.ok:
            try:
                img = self.renderer.render(bid, 0, evo)
                if img is not None and img.getbbox() is None:
                    img = None
            except Exception:
                traceback.print_exc()
                img = None
        if img is None:
            img = M.portrait_fallback(bid, 256, evo)
        tex = Texture(img)
        tex.filtering = True
        self.previews[(bid, evo)] = tex
        return tex

    def preview(self, bird_id, evolved=False):
        key = (bird_id, bool(evolved))
        if key not in self.previews:
            if bool(evolved) and not D.get_bird(bird_id)["can_evolve"]:
                return self.preview(bird_id, False)
            return self._render_preview(bird_id, bool(evolved))
        return self.previews[key]

    def _finish_boot(self):
        self.boot = None
        if self.loading:
            self.loading.destroy()
            self.loading = None
        self.goto("menu")
        msg = getattr(self, "_boot_toast", None)
        if msg:
            self.toast(*msg)
        if self.save.stats["battles"] == 0:
            self.toast("Добро пожаловать в Магистральск! Жмите ИГРАТЬ.", UI["cyan"])

    # ── экраны ───────────────────────────────────────────────────────────
    def quality(self):
        return D.QUALITY_PRESETS.get(self.save.settings.get("quality", "medium"), D.QUALITY_PRESETS["medium"])

    def goto(self, name, **kw):
        if self.admin is not None:
            self.close_admin()
        for m in list(self.modals):
            self.close_modal(m)
        if self.screen is not None:
            self.screen.destroy()
            self.screen = None
        mouse.locked = False
        mouse.visible = True
        window.fps_counter.enabled = bool(self.save.settings.get("show_fps"))
        cls = {
            "menu": U.MenuScreen, "hangar": U.HangarScreen, "shop": U.ShopScreen,
            "select": U.SelectScreen, "settings": U.SettingsScreen, "results": U.ResultsScreen,
        }[name]
        self.screen_name = name
        self.screen_kw = kw
        self.screen = cls(self, **kw)

    def refresh_screen(self):
        sc = self.screen
        if sc is None:
            return
        if hasattr(sc, "_refresh_all"):
            sc._refresh_all()
        elif hasattr(sc, "_build") and not getattr(sc, "hatch", None):
            sc._build()
        elif hasattr(sc, "top") and sc.top is not None:
            sc.top.refresh()
        if self.screen_name == "menu":
            self.goto("menu")

    # ── бой ──────────────────────────────────────────────────────────────
    def start_battle(self, mode, map_id, difficulty):
        from battle import Battle
        if self.screen is not None:
            self.screen.destroy()
            self.screen = None
        self.screen_name = None
        for m in list(self.modals):
            self.close_modal(m)
        self.stage.deactivate()
        self.audio.stop_music()
        window.fps_counter.enabled = False
        md = D.MODES[mode]
        self.loading = U.LoadingScreen(f"{md['name']} · {D.MAPS[map_id]['name']}",
                                       subtitle=D.DIFFICULTIES[difficulty]["name"])

        def progress(f, s):
            if self.loading:
                self.loading.set(f, s)
            try:
                base.graphicsEngine.renderFrame()  # noqa: F821  (builtin ShowBase)
            except Exception:
                pass

        progress(0.02, "Подготовка арены")
        progress(0.04, "Подготовка арены")
        try:
            self.battle = Battle(self, mode, map_id, difficulty, self.save.selected, progress=progress)
        except Exception:
            tb = traceback.format_exc()
            print(tb)
            if self.loading:
                self.loading.destroy()
                self.loading = None
            self.battle = None
            self.goto("menu")
            self.toast("Не удалось начать бой — подробности в консоли", UI["red"])
            return
        if self.loading:
            self.loading.destroy()
            self.loading = None

    def end_battle(self, result):
        """Вызывается боем; реальная смена экрана — в начале следующего кадра."""
        if self.pending_end is None:
            self.pending_end = result

    def _process_end(self):
        result = self.pending_end
        self.pending_end = None
        for m in list(self.modals):
            self.close_modal(m)
        if self.battle is not None:
            try:
                self.battle.destroy()
            except Exception:
                traceback.print_exc()
            self.battle = None
        msgs = []
        if result is not None:
            res = self.save.apply_battle(result)
            if isinstance(res, (list, tuple)):
                msgs = [m for m in res if isinstance(m, str)]
            elif isinstance(res, dict):
                msgs = [m for m in res.get("messages", []) if isinstance(m, str)]
            self.save.save()
            self.goto("results", result=result)
        else:
            self.goto("menu")
        for m in msgs[:3]:
            self.toast(m, UI["amber"])

    # ── тосты и модалки ──────────────────────────────────────────────────
    def toast(self, text, color=None):
        y = -0.44 + 0.058 * len(self.toasts)
        t = U.Toast(self.toast_root, text, color or UI["cyan"], y)
        self.toasts.append(t)
        if len(self.toasts) > 5:
            old = self.toasts.pop(0)
            destroy(old)
            self._relayout_toasts()
        self.audio.play("toast", 0.35, min_gap=0.15)

    def _relayout_toasts(self):
        for i, t in enumerate(self.toasts):
            t.y = -0.44 + 0.058 * i

    def modal(self, title, text, on_yes=None, yes="ДА", no="ОТМЕНА", on_no=None, danger=False):
        m = U.Modal(self, title, text, on_yes=on_yes, on_no=on_no, yes=yes, no=no, danger=danger)
        self.modals.append(m)
        mouse.locked = False
        mouse.visible = True
        return m

    def close_modal(self, m):
        if m in self.modals:
            self.modals.remove(m)
            m.destroy()
        if self.battle is not None and not self.modals and not self.battle.paused and not self.battle.ended:
            mouse.locked = True
            mouse.visible = False

    def modal_open(self):
        return bool(self.modals)

    def open_admin(self):
        if self.admin is None:
            self.admin = U.AdminPanel(self)
            self.audio.play("zap", 0.7)

    def close_admin(self):
        if self.admin is not None:
            self.admin.destroy()
            self.admin = None
            self.refresh_screen()

    def ask_quit(self):
        self.modal("Выйти из игры?", "Прогресс сохранится автоматически.", on_yes=self.quit, yes="ВЫЙТИ",
                   no="ОСТАТЬСЯ")

    def quit(self):
        self.save.save()
        application.quit()

    def _atexit(self):
        try:
            self.save.save()
        except Exception:
            pass

    def reset_progress(self):
        self.save.reset(keep_settings=True)
        self.goto("menu")
        self.toast("Прогресс сброшен", UI["red"])

    # ── настройки ────────────────────────────────────────────────────────
    def set_setting(self, key, value):
        self.save.set_setting(key, value)
        v = self.save.settings.get(key)
        if key == "fullscreen":
            try:
                window.fullscreen = bool(v)
            except Exception:
                pass
        elif key == "show_fps":
            window.fps_counter.enabled = bool(v) and self.battle is None
        elif key == "quality" and self.stage is not None:
            self.stage.fx.quality = self.quality()["particles"]

    # ── кадр ─────────────────────────────────────────────────────────────
    def update(self, dt):
        if self.crashed:
            return
        self.save.autosave(dt)
        self.audio.update(dt)
        if self.boot is not None:
            try:
                next(self.boot)
            except StopIteration:
                self._finish_boot()
            return
        if self.pending_end is not None:
            self._process_end()
            return
        if self.battle is not None:
            self.battle.update(utime.dt)
        else:
            if self.stage is not None:
                self.stage.update(dt)
            if self.screen is not None:
                self.screen.update(dt)
        alive = []
        for t in self.toasts:
            if t.tick(dt):
                alive.append(t)
            else:
                destroy(t)
        if len(alive) != len(self.toasts):
            self.toasts = alive
            self._relayout_toasts()

    def input(self, key):
        if self.crashed or self.boot is not None:
            return
        if self.modals:
            if key == "escape":
                self.modals[-1]._no()
            elif key == "enter":
                self.modals[-1]._yes()
            return
        if self.admin is not None:
            if key == "escape":
                self.close_admin()
            return
        if self.battle is not None:
            self.battle.input(key)
            return
        if self.stage is not None:
            self.stage.input(key)
        if self.screen is not None:
            self.screen.input(key)

    def crash(self, tb):
        """Ошибка в кадре: печатаем, сохраняем прогресс и пытаемся вернуться в меню."""
        print(tb)
        try:
            self.save.save()
        except Exception:
            pass
        if getattr(self, "_crash_guard", 0) > 3:
            self.crashed = True
            return
        self._crash_guard = getattr(self, "_crash_guard", 0) + 1
        try:
            if self.battle is not None:
                try:
                    self.battle.destroy()
                except Exception:
                    pass
                self.battle = None
            self.pending_end = None
            self.boot = None
            if self.loading:
                self.loading.destroy()
                self.loading = None
            if self.stage is None:
                self.stage = U.Stage(self)
            self.goto("menu")
            self.toast("Произошла ошибка — вернулись в меню (см. консоль)", UI["red"])
        except Exception:
            print(traceback.format_exc())
            self.crashed = True

    def run(self):
        self.app.run()


def main():
    game = Game()
    game.run()


if __name__ == "__main__":
    main()
