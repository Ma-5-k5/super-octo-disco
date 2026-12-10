# -*- coding: utf-8 -*-
"""
BIRD GAME 3 — шаг после установки (запускается установщиком из папки игры).

  python installer/postinstall.py --quality medium --window windowed [--audio] [--check]

  --check     проверить, что ursina / panda3d / numpy / pillow импортируются
  --quality   пресет графики для первого запуска: low / medium / high
  --window    режим окна: windowed / borderless / fullscreen
  --volume    общая громкость 0..100
  --audio     заранее синтезировать музыку и звуки (иначе — при первом запуске)
  --icon      нарисовать иконку для ярлыков (icon.ico / icon.png)

Печатает понятные строки «[i/n] …» — установщик показывает их в окне журнала.
"""

import argparse
import json
import os
import sys
import time

GAME_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(GAME_DIR)
if GAME_DIR not in sys.path:
    sys.path.insert(0, GAME_DIR)


def say(msg):
    print(msg, flush=True)


def check():
    import importlib
    ok = True
    for mod, label in (("numpy", "numpy"), ("PIL", "Pillow"), ("panda3d", "Panda3D"), ("ursina", "Ursina"),
                       ("screeninfo", "screeninfo")):
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", "")
            if mod == "panda3d":
                from panda3d.core import PandaSystem
                ver = PandaSystem.getVersionString()
            say(f"    {label} {ver} — OK")
        except Exception as e:
            ok = False
            say(f"    {label} — ОШИБКА: {e}")
    if sys.version_info < (3, 10):
        ok = False
        say(f"    Python {sys.version.split()[0]} — нужен 3.10 или новее")
    return ok


def write_settings(quality, window, volume):
    st = {"quality": quality, "window_mode": window}
    if volume is not None:
        st["master"] = max(0.0, min(1.0, volume / 100.0))
    with open(os.path.join(GAME_DIR, "install_settings.json"), "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    names = {"low": "Низкие", "medium": "Средние", "high": "Высокие"}
    wn = {"windowed": "оконный", "borderless": "без рамки", "fullscreen": "полный экран"}
    say(f"    графика: {names.get(quality, quality)}, окно: {wn.get(window, window)}")


def make_icon():
    """Иконка для ярлыков (.ico в Windows, .png в Linux/macOS) — тем же кодом, что и в игре."""
    import display
    p = display.make_icon(GAME_DIR)
    say(f"    иконка: {p}")
    return p


def gen_audio():
    import audio as A
    if not A.needs_generation():
        say("    звук уже готов")
        return
    t = time.time()
    last = -1
    for frac, lbl in A.generate_all():
        pct = int(frac * 100)
        if pct // 10 != last // 10:
            say(f"    {pct:3d}%  {lbl}")
            last = pct
    say(f"    готово за {time.time() - t:.0f} с")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--quality", default=None, choices=["low", "medium", "high"])
    ap.add_argument("--window", default="windowed", choices=["windowed", "borderless", "fullscreen"])
    ap.add_argument("--volume", type=int, default=None)
    ap.add_argument("--audio", action="store_true")
    ap.add_argument("--icon", action="store_true")
    a = ap.parse_args()
    steps = [n for n, on in (("check", a.check), ("settings", a.quality is not None), ("icon", a.icon),
                             ("audio", a.audio)) if on]
    code = 0
    for i, st in enumerate(steps, 1):
        if st == "check":
            say(f"[{i}/{len(steps)}] Проверка библиотек")
            if not check():
                say("Библиотеки не установились — см. журнал выше.")
                return 2
        elif st == "settings":
            say(f"[{i}/{len(steps)}] Настройки первого запуска")
            write_settings(a.quality, a.window, a.volume)
        elif st == "icon":
            say(f"[{i}/{len(steps)}] Иконка")
            try:
                make_icon()
            except Exception as e:
                say(f"    не удалось: {e}")
        elif st == "audio":
            say(f"[{i}/{len(steps)}] Синтез музыки и звуков")
            try:
                gen_audio()
            except Exception as e:
                code = 1
                say(f"    не удалось ({e}) — звук создастся при первом запуске")
    say("Готово.")
    return code


if __name__ == "__main__":
    sys.exit(main())
