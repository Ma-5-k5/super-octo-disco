# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.9 — audio.py
Весь звук синтезируется numpy-ом и при первом запуске пишется в .wav в папку audio/
(дальше — из кэша). Проигрывание — через ursina.Audio.

Музыка:
  • menu    — энергичный фонк: соло 808 во вступлении, новый слой каждые 6 тактов
  • shop    — кантри-ферма
  • battle0..3 — 4 боевых трека: свой темп, тональность, ритм и доп. инструмент
      слои: core → slap → cowbell → pads → extra → counter (+ climax)
SFX: клик, взмах, клев, попадание, рывок, выстрел, нова, ульта, гипер, урон, монета,
     лечение, убийство, смерть, зона, предупреждение, трещина, разрушение, звезда,
     уровень, эволюция, фанфары, победа, поражение, сердцебиение и др.
"""

import json
import math
import os
import random
import time
import wave
from pathlib import Path

import numpy as np

import data as D

GAME_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR = os.path.join(GAME_DIR, "audio")
AUDIO_VERSION = 5
SR = 22050
TAU = 2.0 * math.pi

_rng = np.random.default_rng(20261209)


# ═══════════════════════════════════════════════════════════════════════════
#  БАЗОВЫЕ ГЕНЕРАТОРЫ
# ═══════════════════════════════════════════════════════════════════════════

def ns(sec):
    return max(1, int(sec * SR))


def tarr(n):
    return np.arange(n) / SR


def midi_hz(m):
    return 440.0 * 2.0 ** ((m - 69) / 12.0)


def noise(n):
    return _rng.uniform(-1.0, 1.0, n)


def phase_of(freq, n):
    """Фаза для постоянной частоты или массива мгновенных частот."""
    if np.isscalar(freq):
        return TAU * freq * tarr(n)
    return TAU * np.cumsum(freq) / SR


def sine(freq, n):
    return np.sin(phase_of(freq, n))


def saw_bl(freq, n, max_h=28, ph=None):
    """Полосно-ограниченная пила (сумма гармоник)."""
    f0 = freq if np.isscalar(freq) else float(np.mean(freq))
    if ph is None:
        ph = phase_of(freq, n)
    nh = int(max(1, min(max_h, (SR * 0.45) / max(f0, 20.0))))
    y = np.zeros(n)
    for k in range(1, nh + 1):
        y += np.sin(k * ph) / k
    return y * (2.0 / math.pi)


def square_bl(freq, n, max_h=25, ph=None):
    f0 = freq if np.isscalar(freq) else float(np.mean(freq))
    if ph is None:
        ph = phase_of(freq, n)
    nh = int(max(1, min(max_h, (SR * 0.45) / max(f0, 20.0))))
    y = np.zeros(n)
    for k in range(1, nh + 1, 2):
        y += np.sin(k * ph) / k
    return y * (4.0 / math.pi)


def tri(freq, n):
    ph = phase_of(freq, n) / TAU
    return 2.0 * np.abs(2.0 * (ph % 1.0) - 1.0) - 1.0


def vibrato_freq(f, n, rate=5.5, depth_semi=0.15, delay=0.15):
    t = tarr(n)
    ramp = np.clip((t - delay) / 0.25, 0.0, 1.0)
    return f * 2.0 ** (depth_semi * ramp * np.sin(TAU * rate * t) / 12.0)


def glide_freq(f0, f1, n, glide_time=0.12):
    t = tarr(n)
    k = np.clip(t / max(glide_time, 1e-3), 0.0, 1.0)
    k = k * k * (3 - 2 * k)
    return f0 * (f1 / f0) ** k


# ── огибающие ─────────────────────────────────────────────────────────────

def env_perc(n, decay, attack=0.002):
    t = tarr(n)
    a = np.clip(t / max(attack, 1e-4), 0.0, 1.0)
    return a * np.exp(-t / max(decay, 1e-4))


def env_adsr(n, a=0.01, d=0.1, s=0.7, r=0.1, gate=None):
    """gate — длительность удержания (сек) до релиза; по умолчанию — всё минус r."""
    t = tarr(n)
    total = n / SR
    if gate is None:
        gate = max(0.0, total - r)
    e = np.where(t < a, t / max(a, 1e-4),
                 np.where(t < a + d, 1.0 - (1.0 - s) * (t - a) / max(d, 1e-4), s))
    rel = np.clip((t - gate) / max(r, 1e-4), 0.0, 1.0)
    return e * (1.0 - rel)


# ── фильтры (FFT, нерекурсивные — быстро на numpy) ───────────────────────

def fft_filter(x, lo=None, hi=None, order=2):
    n = len(x)
    if n < 4:
        return x
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / SR)
    H = np.ones_like(f)
    if hi:
        H *= 1.0 / np.sqrt(1.0 + (f / hi) ** (2 * order))
    if lo:
        H *= 1.0 / np.sqrt(1.0 + (lo / np.maximum(f, 1e-3)) ** (2 * order))
    return np.fft.irfft(X * H, n)


def sweep_filter(x, env, lo_cut, hi_cut):
    """Имитация фильтр-огибающей: смесь тёмной и яркой версии по env (0..1)."""
    dark = fft_filter(x, hi=lo_cut)
    bright = fft_filter(x, hi=hi_cut)
    return dark + (bright - dark) * env


def drive(x, amount=2.0):
    return np.tanh(x * amount) / np.tanh(amount)


def norm(x, peak=0.9):
    m = np.max(np.abs(x)) if len(x) else 0.0
    if m < 1e-9:
        return x
    return x * (peak / m)


def fade_edges(x, fin=0.002, fout=0.01):
    n = len(x)
    a = min(n, ns(fin))
    b = min(n, ns(fout))
    if a > 0:
        x[:a] *= np.linspace(0, 1, a)
    if b > 0:
        x[-b:] *= np.linspace(1, 0, b)
    return x


def mix(*parts):
    n = max(len(p) for p in parts)
    out = np.zeros(n)
    for p in parts:
        out[:len(p)] += p
    return out


def pad_to(x, n):
    if len(x) >= n:
        return x[:n]
    return np.concatenate([x, np.zeros(n - len(x))])


def delay_fx(x, time_s=0.18, fb=0.35, mixv=0.3, taps=4):
    out = x.copy()
    d = ns(time_s)
    g = mixv
    for i in range(1, taps + 1):
        if d * i >= len(x):
            break
        out[d * i:] += x[:-d * i] * g
        g *= fb
    return out


def reverb(x, size=0.35, mixv=0.25):
    """Дешёвая «комнатная» реверберация из нескольких затухающих отражений."""
    out = x.copy()
    for k, dt in enumerate((0.029, 0.037, 0.043, 0.053, 0.067, 0.079)):
        d = ns(dt * (1 + size))
        g = mixv * (0.7 ** k)
        if d < len(x):
            out[d:] += fft_filter(x[:-d], hi=3500) * g
    return out


# ═══════════════════════════════════════════════════════════════════════════
#  УДАРНЫЕ
# ═══════════════════════════════════════════════════════════════════════════

def kick(dur=0.42, f0=165.0, f1=46.0, decay=0.28, click=0.35, punch=1.6):
    n = ns(dur)
    t = tarr(n)
    f = f1 + (f0 - f1) * np.exp(-t * 28.0)
    y = np.sin(phase_of(f, n)) * np.exp(-t / decay)
    c = fft_filter(noise(n), lo=1500) * np.exp(-t / 0.004) * click
    return drive(y + c, punch)


def snare(dur=0.26, tone=190.0, decay=0.13, noise_amt=0.85, bright=6000.0):
    n = ns(dur)
    t = tarr(n)
    body = np.sin(phase_of(tone * (1 + 0.5 * np.exp(-t * 40)), n)) * np.exp(-t / 0.06)
    nz = fft_filter(noise(n), lo=900, hi=bright) * np.exp(-t / decay) * noise_amt
    return drive(body * 0.6 + nz, 1.4)


def clap(dur=0.32):
    n = ns(dur)
    t = tarr(n)
    nz = fft_filter(noise(n), lo=800, hi=5000)
    e = np.zeros(n)
    for off in (0.0, 0.011, 0.022):
        e += np.exp(-np.clip(t - off, 0, None) / 0.008) * (t >= off)
    e += np.exp(-np.clip(t - 0.03, 0, None) / 0.11) * (t >= 0.03) * 0.8
    return nz * e


def hat(dur=0.05, open_=False):
    n = ns(0.35 if open_ else dur)
    t = tarr(n)
    nz = fft_filter(noise(n), lo=7000)
    return nz * np.exp(-t / (0.12 if open_ else 0.018))


def shaker(dur=0.09):
    n = ns(dur)
    t = tarr(n)
    nz = fft_filter(noise(n), lo=4500, hi=11000)
    return nz * np.sin(np.clip(t / dur, 0, 1) * math.pi) ** 2


def rim(dur=0.06):
    n = ns(dur)
    t = tarr(n)
    y = np.sin(TAU * 1650 * t) * 0.6 + np.sin(TAU * 480 * t) * 0.5
    return (y + fft_filter(noise(n), lo=2000) * 0.4) * np.exp(-t / 0.012)


def cowbell(freq=560.0, dur=0.3):
    """Питчевый ковбелл (две «квадратные» частоты + полосовой фильтр)."""
    n = ns(dur)
    t = tarr(n)
    y = square_bl(freq, n, 9) + square_bl(freq * 1.48, n, 7) * 0.8
    y = fft_filter(y, lo=420, hi=3800)
    e = 0.65 * np.exp(-t / 0.04) + 0.35 * np.exp(-t / 0.22)
    return y * e


def tom(freq=120.0, dur=0.35):
    n = ns(dur)
    t = tarr(n)
    f = freq * (1 + 0.6 * np.exp(-t * 18))
    return np.sin(phase_of(f, n)) * np.exp(-t / 0.15)


def crash(dur=1.6):
    n = ns(dur)
    t = tarr(n)
    nz = fft_filter(noise(n), lo=3500, hi=12000)
    return nz * (0.3 * np.exp(-t / 0.05) + 0.7 * np.exp(-t / 0.55))


def woodblock(freq=900.0):
    n = ns(0.08)
    t = tarr(n)
    return (np.sin(TAU * freq * t) + 0.4 * np.sin(TAU * freq * 2.7 * t)) * np.exp(-t / 0.018)


def riser(dur=2.0, f_lo=300.0, f_hi=6000.0):
    n = ns(dur)
    t = tarr(n)
    nz = noise(n)
    out = np.zeros(n)
    segs = 16
    for i in range(segs):
        a, b = i * n // segs, (i + 1) * n // segs
        fc = f_lo * (f_hi / f_lo) ** (i / (segs - 1))
        out[a:b] = fft_filter(nz[a:b], lo=fc * 0.5, hi=fc * 1.5)
    return out * (t / (dur)) ** 2


# ═══════════════════════════════════════════════════════════════════════════
#  ИНСТРУМЕНТЫ
# ═══════════════════════════════════════════════════════════════════════════

def sub808(f, dur, glide_to=None, glide_time=0.12, dist=2.2):
    n = ns(dur + 0.08)
    freq = glide_freq(f, glide_to, n, glide_time) if glide_to else f
    t = tarr(n)
    y = np.sin(phase_of(freq, n))
    y = drive(y * 1.2, dist)
    e = env_adsr(n, 0.004, 0.25, 0.75, 0.08, gate=dur)
    click = np.sin(TAU * f * 4 * t) * np.exp(-t / 0.006) * 0.3
    return (y * e + click)


def subbass(f, dur):
    n = ns(dur + 0.05)
    y = np.sin(phase_of(f, n)) + 0.25 * np.sin(phase_of(f * 2, n))
    return y * env_adsr(n, 0.005, 0.1, 0.8, 0.05, gate=dur)


def slap(f, dur):
    n = ns(dur + 0.06)
    t = tarr(n)
    y = saw_bl(f, n, 30) * 0.7 + square_bl(f, n, 15) * 0.3
    fe = np.exp(-t / 0.09)
    y = sweep_filter(y, fe, 380.0, 4200.0)
    pop = np.sin(TAU * f * 8 * t) * np.exp(-t / 0.01) * 0.35
    e = env_adsr(n, 0.002, 0.18, 0.45, 0.05, gate=dur)
    return drive((y + pop) * e, 1.5)


def pluck(f, dur, bright=1.0, decay=0.6):
    n = ns(dur + decay)
    t = tarr(n)
    y = np.zeros(n)
    for k in range(1, 13):
        if f * k > SR * 0.45:
            break
        amp = (1.0 / k) * (bright ** (k * 0.3))
        y += amp * np.sin(TAU * f * k * t + k * 0.7) * np.exp(-t * (1.6 + k * 0.9) / max(decay, 0.05))
    y *= np.clip(t / 0.002, 0, 1)
    return y


def banjo(f, dur):
    n = ns(dur + 0.35)
    t = tarr(n)
    fr = f * (1 + 0.012 * np.exp(-t * 30))
    ph = phase_of(fr, n)
    y = np.zeros(n)
    for k in range(1, 15):
        if f * k > SR * 0.45:
            break
        y += (1.0 / k ** 0.8) * np.sin(k * ph) * np.exp(-t * (6 + k * 2.2))
    twang = fft_filter(noise(n), lo=2500) * np.exp(-t / 0.004) * 0.25
    return (y + twang) * np.clip(t / 0.001, 0, 1)


def pad(f, dur, bright=1400.0, attack=0.35, release=0.45):
    n = ns(dur + release)
    y = np.zeros(n)
    for det in (-0.11, 0.0, 0.12):
        y += saw_bl(f * 2 ** (det / 12), n, 20)
    y = fft_filter(y, hi=bright)
    return y * env_adsr(n, attack, 0.3, 0.8, release, gate=dur) / 3.0


def strings(f, dur, attack=0.14, release=0.35):
    n = ns(dur + release)
    y = np.zeros(n)
    for det in (-0.09, -0.03, 0.04, 0.1):
        fr = vibrato_freq(f * 2 ** (det / 12), n, rate=5.2 + det, depth_semi=0.12, delay=0.2)
        y += saw_bl(fr, n, 24)
    y = fft_filter(y, lo=120, hi=2800)
    return y * env_adsr(n, attack, 0.2, 0.85, release, gate=dur) / 4.0


def brass(f, dur):
    n = ns(dur + 0.12)
    t = tarr(n)
    scoop = f * 2 ** (-0.6 * np.exp(-t * 30) / 12)
    fr = vibrato_freq(1.0, n, 5.0, 0.1, 0.25) * scoop
    y = saw_bl(fr, n, 30)
    fe = np.clip(1.0 - np.exp(-t / 0.04), 0, 1) * (0.6 + 0.4 * np.exp(-t / 0.3))
    y = sweep_filter(y, fe, 500.0, 3600.0)
    return drive(y * env_adsr(n, 0.025, 0.15, 0.8, 0.1, gate=dur), 1.3)


def lead_sq(f, dur, vib=0.18):
    n = ns(dur + 0.08)
    fr = vibrato_freq(f, n, 6.0, vib, 0.12)
    ph = phase_of(fr, n)
    y = square_bl(fr, n, 15, ph) * 0.55 + saw_bl(fr, n, 20, ph) * 0.45
    y = fft_filter(y, hi=3600)
    return y * env_adsr(n, 0.01, 0.12, 0.7, 0.07, gate=dur)


def supersaw(f, dur, bright=5000.0):
    n = ns(dur + 0.15)
    y = np.zeros(n)
    for det in (-0.2, -0.1, -0.03, 0.03, 0.1, 0.2):
        y += saw_bl(f * 2 ** (det / 12), n, 26)
    y = fft_filter(y, hi=bright) / 4.0
    return y * env_adsr(n, 0.01, 0.2, 0.75, 0.12, gate=dur)


def phonk_lead(f, dur):
    """«Мемфис»-лид: расстроенная пила с воблом и перегрузом."""
    n = ns(dur + 0.1)
    t = tarr(n)
    wob = 1.0 + 0.006 * np.sin(TAU * 7.0 * t)
    y = saw_bl(f * wob, n, 22) + saw_bl(f * 1.006 * wob, n, 22) * 0.8 + square_bl(f / 2, n, 9) * 0.4
    y = fft_filter(y, lo=150, hi=2600)
    return drive(y * env_adsr(n, 0.02, 0.2, 0.75, 0.1, gate=dur), 2.2)


def vox(f, dur, vowel=0):
    """Формантная «вокальная» вспышка (хор для фонка)."""
    n = ns(dur + 0.1)
    src = saw_bl(vibrato_freq(f, n, 5.0, 0.2, 0.05), n, 30)
    forms = [(700, 1200), (400, 2000), (550, 900)][vowel % 3]
    y = fft_filter(src, lo=forms[0] * 0.7, hi=forms[0] * 1.3, order=2) + \
        0.6 * fft_filter(src, lo=forms[1] * 0.8, hi=forms[1] * 1.25, order=2)
    return y * env_adsr(n, 0.03, 0.1, 0.7, 0.1, gate=dur)


def fiddle(f, dur):
    n = ns(dur + 0.1)
    fr = vibrato_freq(f, n, 6.2, 0.2, 0.08)
    y = saw_bl(fr, n, 28)
    y = fft_filter(y, lo=250, hi=3200)
    bow = fft_filter(noise(n), lo=2000, hi=6000) * 0.06
    return (y + bow) * env_adsr(n, 0.04, 0.1, 0.85, 0.08, gate=dur)


def harmonica(f, dur):
    n = ns(dur + 0.1)
    t = tarr(n)
    fr = vibrato_freq(f, n, 5.0, 0.12, 0.1)
    ph = phase_of(fr, n)
    y = square_bl(fr, n, 11, ph) * 0.5 + np.sin(ph) * 0.5
    y = fft_filter(y, lo=400, hi=3000) * (1.0 + 0.15 * np.sin(TAU * 6 * t))
    return y * env_adsr(n, 0.03, 0.1, 0.8, 0.08, gate=dur)


def bell(f, dur, decay=1.2):
    n = ns(dur + decay)
    t = tarr(n)
    mod = 2.2 * np.exp(-t * 3.0) * np.sin(TAU * f * 3.5 * t)
    return np.sin(TAU * f * t + mod) * np.exp(-t / decay * 2.0)


def organ(f, dur):
    n = ns(dur + 0.05)
    t = tarr(n)
    y = np.sin(TAU * f * t) + 0.5 * np.sin(TAU * f * 2 * t) + 0.3 * np.sin(TAU * f * 3 * t)
    return y * env_adsr(n, 0.01, 0.05, 0.9, 0.05, gate=dur)


def strum(notes_hz, dur, spread=0.014, inst=pluck):
    parts = []
    for i, f in enumerate(notes_hz):
        s = inst(f, dur)
        parts.append(np.concatenate([np.zeros(ns(spread * i)), s]))
    return mix(*parts)


# ═══════════════════════════════════════════════════════════════════════════
#  МУЗЫКАЛЬНАЯ ТЕОРИЯ И СЕКВЕНСОР
# ═══════════════════════════════════════════════════════════════════════════

SCALES = {
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "harm": [0, 2, 3, 5, 7, 8, 11],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "phrygian": [0, 1, 3, 5, 7, 8, 10],
    "major": [0, 2, 4, 5, 7, 9, 11],
    "mixo": [0, 2, 4, 5, 7, 9, 10],
}


def sn(root, scale, d):
    """MIDI-нота по ступени d (может быть отрицательной/больше 7)."""
    sc = SCALES[scale]
    o, i = divmod(int(d), len(sc))
    return root + 12 * o + sc[i]


def chord(root, scale, degree, size=3, octave=0):
    return [sn(root, scale, degree + 2 * i) + 12 * octave for i in range(size)]


class Loop:
    """Буфер слоя. Хвосты звуков после конца заворачиваются в начало — луп бесшовный."""

    def __init__(self, seconds):
        self.n = ns(seconds)
        self.buf = np.zeros(self.n)

    def add(self, snd, t_sec, gain=1.0):
        if gain == 0 or len(snd) == 0:
            return
        i = int(round(t_sec * SR)) % self.n
        s = snd * gain
        while len(s):
            k = min(len(s), self.n - i)
            self.buf[i:i + k] += s[:k]
            s = s[k:]
            i = 0

    def out(self, peak):
        return norm(self.buf, peak)


def pat(s):
    """'x..x' -> индексы шагов с символом != '.'; возвращает [(шаг, символ)]."""
    s = s.replace(" ", "").replace("|", "")
    return [(i, c) for i, c in enumerate(s) if c != "."]


# ═══════════════════════════════════════════════════════════════════════════
#  БОЕВЫЕ ТРЕКИ (4)
# ═══════════════════════════════════════════════════════════════════════════

BATTLE_TRACKS = [
    {
        "name": "Перья в огне", "bpm": 150, "root": 40, "scale": "minor",
        "prog": [0, 0, 5, 5, 2, 2, 6, 6], "extra": "brass", "swing": 0.0,
        "kick":  "x...x...x...x...",
        "snare": "....x.......x...",
        "ghost": "..........g....g",
        "hat":   "x.x.x.x.x.x.x.x.",
        "ohat":  "..o...o...o...o.",
        "slap":  "R..R.O.R..R.fR.O",
        "cow":   [(0, 7), (3, 7), (6, 9), (8, 7), (10, 11), (12, 9), (14, 7)],
        "stabs": "x..x..x...x.x...",
        "counter": [(0, 4, 7), (4, 2, 9), (6, 2, 10), (8, 6, 11), (14, 2, 10),
                    (16, 4, 9), (20, 4, 7), (24, 8, 6),
                    (32, 4, 7), (36, 2, 9), (38, 2, 10), (40, 6, 11), (46, 2, 12),
                    (48, 4, 14), (52, 4, 12), (56, 8, 11)],
    },
    {
        "name": "Провода ЛЭП", "bpm": 128, "root": 45, "scale": "harm",
        "prog": [0, 0, 5, 5, 3, 3, 4, 4], "extra": "strings", "swing": 0.0,
        "kick":  "x......xx.x.....",
        "snare": "....x..g....x...",
        "ghost": ".g.....g..g....g",
        "hat":   "x.xxx.xxx.xxx.xx",
        "ohat":  "......o.......o.",
        "slap":  "R.R..O..R.fR..O.",
        "cow":   [(0, 9), (2, 11), (4, 9), (7, 7), (10, 9), (12, 14), (14, 11)],
        "stabs": "x.......x.......",
        "counter": [(0, 6, 9), (6, 2, 11), (8, 4, 12), (12, 4, 11), (16, 8, 9),
                    (24, 4, 7), (28, 4, 8),
                    (32, 6, 9), (38, 2, 11), (40, 4, 12), (44, 4, 14), (48, 8, 13),
                    (56, 4, 11), (60, 4, 13)],
    },
    {
        "name": "Неоновый клюв", "bpm": 140, "root": 37, "scale": "minor",
        "prog": [0, 0, 5, 5, 2, 2, 6, 6], "extra": "pluck", "swing": 0.0,
        "kick":  "x.....x...x.....",
        "snare": "........x.......",
        "ghost": "...............g",
        "hat":   "x.x.x.x.x.x.xxxx",
        "ohat":  "....o.......o...",
        "slap":  "R.....R.O.R...fR",
        "cow":   [(0, 7), (3, 9), (6, 7), (8, 4), (11, 7), (14, 9)],
        "stabs": "x.....x.....x...",
        "counter": [(0, 3, 11), (3, 3, 9), (6, 2, 7), (8, 8, 9), (16, 3, 11), (19, 3, 12),
                    (22, 2, 14), (24, 8, 12),
                    (32, 3, 11), (35, 3, 9), (38, 2, 7), (40, 8, 6), (48, 4, 7),
                    (52, 4, 9), (56, 8, 7)],
    },
    {
        "name": "Магистраль", "bpm": 168, "root": 38, "scale": "dorian",
        "prog": [0, 0, 3, 3, 0, 0, 6, 6], "extra": "synth", "swing": 0.0,
        "kick":  "x.........x.....",
        "snare": "....x.......x...",
        "ghost": ".......g.g......",
        "hat":   "x.xxx.x.x.xxx.x.",
        "ohat":  "..o.......o.....",
        "slap":  "R..O..R.R..f.O.R",
        "cow":   [(0, 7), (2, 7), (4, 9), (6, 10), (8, 9), (10, 7), (12, 5), (14, 4)],
        "stabs": "x..x..x.x..x..x.",
        "counter": [(0, 2, 9), (2, 2, 10), (4, 4, 11), (8, 2, 12), (10, 2, 11), (12, 4, 9),
                    (16, 8, 7), (24, 4, 9), (28, 4, 11),
                    (32, 2, 12), (34, 2, 14), (36, 4, 13), (40, 4, 11), (44, 4, 9),
                    (48, 8, 11), (56, 8, 12)],
    },
]

BATTLE_LAYERS = ["core", "slap", "cowbell", "pads", "extra", "counter", "climax"]
BATTLE_PEAKS = {"core": 0.55, "slap": 0.36, "cowbell": 0.24, "pads": 0.24,
                "extra": 0.30, "counter": 0.26, "climax": 0.32}
BATTLE_THRESHOLDS = {"core": -1.0, "slap": 0.12, "cowbell": 0.28, "pads": 0.42,
                     "extra": 0.56, "counter": 0.72, "climax": 99.0}


def compose_battle(idx):
    """Вернуть {слой: np.array} для боевого трека idx и длину лупа (сек)."""
    tr = BATTLE_TRACKS[idx]
    bpm, root, scale = tr["bpm"], tr["root"], tr["scale"]
    beat = 60.0 / bpm
    st = beat / 4.0
    bars = 8
    length = bars * 4 * beat
    L = {name: Loop(length) for name in BATTLE_LAYERS}

    k = kick(f0=150 + idx * 10, decay=0.22 + 0.04 * (idx % 2))
    sn_ = snare(tone=170 + idx * 15, decay=0.12 + 0.02 * idx)
    gh = snare(tone=200, decay=0.05) * 0.3
    hh = hat()
    oh = hat(open_=True)
    cr = crash()
    clp = clap()

    for bar in range(bars):
        b0 = bar * 4 * beat
        deg = tr["prog"][bar]
        croot = sn(root, scale, deg)
        # ── core: барабаны + саб ───────────────────────────────────────────
        for i, _ in pat(tr["kick"]):
            L["core"].add(k, b0 + i * st, 1.0)
        for i, _ in pat(tr["snare"]):
            L["core"].add(sn_, b0 + i * st, 0.85)
            if idx == 2:
                L["core"].add(clp, b0 + i * st, 0.5)
        for i, _ in pat(tr["ghost"]):
            L["core"].add(gh, b0 + i * st, 0.6)
        for i, _ in pat(tr["hat"]):
            L["core"].add(hh, b0 + i * st, 0.32 if i % 4 else 0.45)
        for i, _ in pat(tr["ohat"]):
            L["core"].add(oh, b0 + i * st, 0.22)
        if idx == 2 and bar % 2 == 1:  # трэп-роллы хэтов
            for j in range(6):
                L["core"].add(hh, b0 + 12 * st + j * (4 * st / 6), 0.25)
        for i, _ in pat(tr["kick"]):
            L["core"].add(subbass(midi_hz(croot - 12), st * 3), b0 + i * st, 0.55)

        # ── slap: слэп-бас ────────────────────────────────────────────────
        for i, c in pat(tr["slap"]):
            if c == "R":
                note = croot
            elif c == "O":
                note = croot + 12
            else:
                note = sn(root, scale, deg + 4)
            L["slap"].add(slap(midi_hz(note), st * 1.6), b0 + i * st, 1.0)

        # ── cowbell: питчевый ковбелл-рифф ────────────────────────────────
        for i, d in tr["cow"]:
            note = sn(root, scale, deg + d) + 12
            L["cowbell"].add(cowbell(midi_hz(note), 0.28), b0 + i * st, 1.0)

        # ── pads: аккорды (по 2 такта) ───────────────────────────────────
        if bar % 2 == 0:
            for m in chord(root, scale, deg, 4, octave=1):
                L["pads"].add(pad(midi_hz(m), 8 * beat - 0.1), b0, 0.5)

        # ── extra: доп. инструмент трека ──────────────────────────────────
        ch = chord(root, scale, deg, 3, octave=1)
        if tr["extra"] == "brass":
            for i, _ in pat(tr["stabs"]):
                for m in ch:
                    L["extra"].add(brass(midi_hz(m + 12), st * 1.4), b0 + i * st, 0.45)
            if bar % 2 == 1:
                L["extra"].add(brass(midi_hz(ch[2] + 12), beat * 2), b0 + 2 * beat, 0.7)
                L["extra"].add(brass(midi_hz(ch[0] + 24), beat * 1.8), b0 + 2 * beat, 0.5)
        elif tr["extra"] == "strings":
            if bar % 2 == 0:
                for m in ch:
                    L["extra"].add(strings(midi_hz(m + 12), 8 * beat - 0.2), b0, 0.45)
            for j in range(8):
                m = ch[(j // 2) % 3] + 24
                L["extra"].add(strings(midi_hz(m), st * 1.8, attack=0.02, release=0.1), b0 + j * 2 * st, 0.3)
        elif tr["extra"] == "pluck":
            order = [0, 1, 2, 1, 0, 2, 1, 2]
            for j in range(16):
                m = ch[order[j % 8]] + (24 if j % 8 >= 4 else 12)
                L["extra"].add(pluck(midi_hz(m), st, bright=1.2, decay=0.35), b0 + j * st, 0.5)
        else:  # synth
            hook = [(0, 3, 0), (3, 3, 2), (6, 2, 4), (8, 4, 5), (12, 2, 4), (14, 2, 2)]
            for i, ln, d in hook:
                m = sn(root, scale, deg + d) + 24
                L["extra"].add(supersaw(midi_hz(m), ln * st * 0.9), b0 + i * st, 0.45)

        # ── climax: крэш, роллы, дополнительная бочка ─────────────────────
        if bar % 4 == 0:
            L["climax"].add(cr, b0, 0.8)
        for j in range(0, 16, 2):
            L["climax"].add(k, b0 + j * st, 0.35)
        if bar == bars - 1:
            for j in range(16):
                L["climax"].add(sn_, b0 + j * st, 0.2 + 0.5 * j / 15)
            L["climax"].add(riser(4 * beat), b0, 0.5)
        for i, _ in pat(tr["stabs"]):
            L["climax"].add(supersaw(midi_hz(ch[0] + 24), st), b0 + i * st, 0.25)

    # ── counter: контр-мелодия (4 такта, повтор) ──────────────────────────
    for rep in range(2):
        r0 = rep * 16 * beat
        for i, ln, d in tr["counter"]:
            m = sn(root, scale, d) + 12 + (12 if (rep == 1 and i >= 48) else 0)
            inst = lead_sq if idx in (0, 3) else (bell if idx == 1 else lead_sq)
            snd = inst(midi_hz(m), ln * st * 0.95)
            L["counter"].add(snd, r0 + i * st, 0.6)
            if idx in (1, 2):
                L["counter"].add(bell(midi_hz(m + 12), ln * st * 0.5, 0.5), r0 + i * st, 0.18)

    L["counter"].buf = delay_fx(L["counter"].buf, beat * 0.75, 0.3, 0.25)
    L["extra"].buf = reverb(L["extra"].buf, 0.3, 0.2)
    L["pads"].buf = reverb(L["pads"].buf, 0.5, 0.3)
    return {name: L[name].out(BATTLE_PEAKS[name]) for name in BATTLE_LAYERS}, length


# ═══════════════════════════════════════════════════════════════════════════
#  МЕНЮ: ЭНЕРГИЧНЫЙ ФОНК (6 тактов на слой)
# ═══════════════════════════════════════════════════════════════════════════

MENU_LAYERS = ["bass", "drums", "cowbell", "pad", "lead", "perc"]
MENU_PEAKS = {"bass": 0.55, "drums": 0.5, "cowbell": 0.28, "pad": 0.22, "lead": 0.26, "perc": 0.22}
MENU_BPM = 132
MENU_BARS = 6


def compose_menu():
    root, scale = 42, "phrygian"   # F# фригийский — мрачный фонк
    beat = 60.0 / MENU_BPM
    st = beat / 4.0
    length = MENU_BARS * 4 * beat
    L = {name: Loop(length) for name in MENU_LAYERS}

    # ── соло 808 (вступление): (шаг из 96, длина в шагах, ступень, глайд-в-ступень)
    bassline = [
        (0, 6, 0, None), (6, 2, 0, None), (8, 4, 3, 2), (12, 4, 0, None),
        (16, 6, 0, None), (22, 2, 1, None), (24, 8, 0, -2),
        (32, 6, 0, None), (38, 2, 0, None), (40, 4, 4, 3), (44, 4, 3, None),
        (48, 6, 1, None), (54, 2, 1, None), (56, 8, 0, None),
        (64, 6, 0, None), (70, 2, 2, None), (72, 4, 3, None), (76, 4, 4, 6),
        (80, 4, 7, None), (84, 4, 5, None), (88, 8, 3, 0),
    ]
    for i, ln, d, g in bassline:
        f0 = midi_hz(sn(root, scale, d) - 12)
        f1 = midi_hz(sn(root, scale, g) - 12) if g is not None else None
        L["bass"].add(sub808(f0, ln * st * 0.95, f1, glide_time=ln * st * 0.5), i * st, 1.0)

    # ── барабаны (халф-тайм): бочка за басом, клэп на «3», хэты с роллами
    k = kick(f0=140, decay=0.25, punch=2.0)
    cl = clap()
    sn_ = snare(tone=220, decay=0.1)
    hh = hat()
    for bar in range(MENU_BARS):
        b0 = bar * 4 * beat
        for i in (0, 6, 10):
            L["drums"].add(k, b0 + i * st, 1.0)
        L["drums"].add(cl, b0 + 8 * st, 0.9)
        L["drums"].add(sn_, b0 + 8 * st, 0.5)
        for j in range(0, 16, 2):
            L["drums"].add(hh, b0 + j * st, 0.35)
        if bar % 2 == 1:
            for j in range(8):
                L["drums"].add(hh, b0 + 12 * st + j * (st / 2), 0.25 + j * 0.03)
        else:
            for j in range(3):
                L["drums"].add(hh, b0 + 14 * st + j * (2 * st / 3), 0.28)

    # ── ковбелл-мелодия (2 такта, ×3) ─────────────────────────────────────
    cow = [(0, 7), (2, 7), (3, 8), (5, 7), (6, 5), (8, 4), (10, 5), (11, 7), (13, 4), (14, 3),
           (16, 7), (18, 7), (19, 8), (21, 10), (22, 9), (24, 8), (26, 7), (27, 5), (29, 4), (30, 1)]
    for rep in range(3):
        r0 = rep * 8 * beat
        for i, d in cow:
            L["cowbell"].add(cowbell(midi_hz(sn(root, scale, d) + 12), 0.3), r0 + i * st, 1.0)

    # ── мрачный пэд + «мемфис»-хор ────────────────────────────────────────
    pad_prog = [0, 1, 0, 5, 3, 4]
    for bar, deg in enumerate(pad_prog):
        for m in chord(root, scale, deg, 3, octave=0):
            L["pad"].add(pad(midi_hz(m), 4 * beat - 0.05, bright=1100, attack=0.2), bar * 4 * beat, 0.5)
        L["pad"].add(vox(midi_hz(sn(root, scale, deg + 4)), beat * 0.9, bar), bar * 4 * beat + 2 * beat, 0.45)

    # ── лид ───────────────────────────────────────────────────────────────
    lead = [(0, 12, 7), (12, 4, 8), (16, 8, 7), (24, 8, 4),
            (32, 12, 5), (44, 4, 4), (48, 8, 3), (56, 8, 1),
            (64, 6, 7), (70, 6, 8), (76, 4, 10), (80, 16, 7)]
    for i, ln, d in lead:
        L["lead"].add(phonk_lead(midi_hz(sn(root, scale, d) + 12), ln * st * 0.95), i * st, 0.8)
    L["lead"].buf = delay_fx(L["lead"].buf, beat * 0.5, 0.35, 0.3)

    # ── перкуссия: открытые хэты, римшоты, свелл ──────────────────────────
    oh = hat(open_=True)
    rm = rim()
    for bar in range(MENU_BARS):
        b0 = bar * 4 * beat
        for j in (2, 6, 10, 14):
            L["perc"].add(oh, b0 + j * st, 0.4)
        for j in (3, 7, 11):
            L["perc"].add(rm, b0 + j * st, 0.35)
        L["perc"].add(tom(110 - bar * 4), b0 + 15 * st, 0.4)
    L["perc"].add(riser(4 * beat, 500, 7000), length - 4 * beat, 0.5)
    L["perc"].add(crash(), 0.0, 0.5)

    return {name: L[name].out(MENU_PEAKS[name]) for name in MENU_LAYERS}, length


# ═══════════════════════════════════════════════════════════════════════════
#  МАГАЗИН: КАНТРИ-ФЕРМА
# ═══════════════════════════════════════════════════════════════════════════

SHOP_LAYERS = ["rhythm", "drums", "banjo", "fiddle", "harmonica", "claps"]
SHOP_PEAKS = {"rhythm": 0.45, "drums": 0.35, "banjo": 0.32, "fiddle": 0.3, "harmonica": 0.22, "claps": 0.2}
SHOP_BPM = 112


def compose_shop():
    root, scale = 43, "major"   # G мажор
    beat = 60.0 / SHOP_BPM
    swing = 0.62

    def t8(bar, eighth):  # свинговые восьмые
        b = bar * 4 * beat + (eighth // 2) * beat
        return b + (beat * swing if eighth % 2 else 0.0)

    bars = 8
    length = bars * 4 * beat
    prog = [0, 3, 0, 4, 0, 3, 4, 0]
    L = {name: Loop(length) for name in SHOP_LAYERS}
    k = kick(f0=120, decay=0.18, punch=1.2)
    brush = fft_filter(noise(ns(0.18)), lo=1500, hi=7000) * env_perc(ns(0.18), 0.07)
    shk = shaker()
    cl = clap()
    wb = woodblock()

    for bar, deg in enumerate(prog):
        b0 = bar * 4 * beat
        ch = chord(root, scale, deg, 3)
        r = sn(root, scale, deg)
        # бум-чик: бас на 1 и 3 (тоника/квинта), гитарный страм на 2 и 4
        L["rhythm"].add(subbass(midi_hz(r - 12), beat * 0.9), b0, 0.9)
        L["rhythm"].add(subbass(midi_hz(sn(root, scale, deg + 4) - 12), beat * 0.9), b0 + 2 * beat, 0.8)
        for bt in (1, 3):
            L["rhythm"].add(strum([midi_hz(m + 12) for m in ch], beat * 0.5, inst=pluck), b0 + bt * beat, 0.55)
        # барабаны
        L["drums"].add(k, b0, 1.0)
        L["drums"].add(k, b0 + 2 * beat, 0.8)
        for bt in (1, 3):
            L["drums"].add(brush, b0 + bt * beat, 0.7)
        for e in range(8):
            L["drums"].add(shk, t8(bar, e), 0.35 if e % 2 else 0.5)
        # банджо: роллы
        roll = [ch[0] + 12, ch[1] + 12, sn(root, scale, 7) + 12, ch[2] + 12,
                ch[0] + 24, ch[1] + 12, sn(root, scale, 7) + 12, ch[2] + 12]
        for e, m in enumerate(roll):
            L["banjo"].add(banjo(midi_hz(m), beat * 0.4), t8(bar, e), 0.6)
        # хлопки и вудблок
        for bt in (1, 3):
            L["claps"].add(cl, b0 + bt * beat, 0.7)
        L["claps"].add(wb, t8(bar, 7), 0.5)

    # скрипка — мелодия (ступень, восьмая-старт, длина в восьмых)
    fid = [(0, 0, 2, 4), (0, 2, 2, 5), (0, 4, 4, 7),
           (1, 0, 2, 7), (1, 2, 2, 5), (1, 4, 2, 4), (1, 6, 2, 2),
           (2, 0, 3, 4), (2, 3, 1, 2), (2, 4, 4, 0),
           (3, 0, 2, 1), (3, 2, 2, 2), (3, 4, 4, 4),
           (4, 0, 2, 4), (4, 2, 2, 5), (4, 4, 4, 7),
           (5, 0, 2, 9), (5, 2, 2, 8), (5, 4, 4, 7),
           (6, 0, 2, 6), (6, 2, 2, 5), (6, 4, 4, 4),
           (7, 0, 6, 7)]
    for bar, e, ln, d in fid:
        L["fiddle"].add(fiddle(midi_hz(sn(root, scale, d) + 12), ln * beat * 0.5 * 0.95), t8(bar, e), 0.75)
    # губная гармошка — филлы в 4 и 8 такте + аккордовые вздохи
    for bar in (3, 7):
        for j, d in enumerate([4, 5, 4, 2, 0]):
            L["harmonica"].add(harmonica(midi_hz(sn(root, scale, d) + 12), beat * 0.4), t8(bar, 3 + j), 0.6)
    for bar in (0, 2, 4, 6):
        for m in chord(root, scale, prog[bar], 3):
            L["harmonica"].add(harmonica(midi_hz(m + 12), beat * 1.6), bar * 4 * beat, 0.25)
    return {name: L[name].out(SHOP_PEAKS[name]) for name in SHOP_LAYERS}, length


# ═══════════════════════════════════════════════════════════════════════════
#  SFX
# ═══════════════════════════════════════════════════════════════════════════

def _chirp(f0, f1, dur, shape="sine"):
    n = ns(dur)
    fr = glide_freq(f0, f1, n, dur)
    if shape == "square":
        return square_bl(fr, n, 9)
    if shape == "saw":
        return saw_bl(fr, n, 14)
    return sine(fr, n)


def _whoosh(dur, lo=300.0, hi=3000.0, rise=True):
    n = ns(dur)
    nz = noise(n)
    out = np.zeros(n)
    segs = 10
    for i in range(segs):
        a, b = i * n // segs, (i + 1) * n // segs
        k = i / (segs - 1)
        if not rise:
            k = 1 - k
        fc = lo * (hi / lo) ** k
        out[a:b] = fft_filter(nz[a:b], lo=fc * 0.5, hi=fc * 1.6)
    t = tarr(n)
    return out * np.sin(np.clip(t / dur, 0, 1) * math.pi) ** 1.5


def _arp(notes, step, inst, dur_each=None, gain_decay=0.92):
    parts = []
    g = 1.0
    for i, m in enumerate(notes):
        s = inst(midi_hz(m), dur_each or step)
        parts.append(np.concatenate([np.zeros(ns(step * i)), s * g]))
        g *= gain_decay
    return mix(*parts)


def _bird_cry(f=1800.0, dur=0.22, down=True):
    n = ns(dur)
    t = tarr(n)
    f1 = f * (0.55 if down else 1.5)
    fr = glide_freq(f, f1, n, dur)
    fm = 1 + 0.03 * np.sin(TAU * 40 * t)
    y = square_bl(fr * fm, n, 6) * 0.5 + sine(fr * fm, n) * 0.5
    return fft_filter(y, lo=500, hi=4500) * env_adsr(n, 0.01, 0.05, 0.8, dur * 0.4)


def sfx_bank():
    """Сгенерировать все SFX. Возвращает {имя: np.array}."""
    S = {}
    n = ns(0.05)
    t = tarr(n)
    S["click"] = (np.sin(TAU * 1300 * t) * np.exp(-t / 0.01) + fft_filter(noise(n), lo=3000) * np.exp(-t / 0.003) * 0.3)
    S["hover"] = np.sin(TAU * 2100 * tarr(ns(0.03))) * np.exp(-tarr(ns(0.03)) / 0.006) * 0.4
    fl = _whoosh(0.2, 200, 1200)
    S["flap"] = fl * (0.6 + 0.4 * np.sin(np.linspace(0, math.pi * 2, len(fl))) ** 2)
    n = ns(0.09)
    t = tarr(n)
    S["peck"] = (sine(glide_freq(1100, 420, n, 0.03), n) * np.exp(-t / 0.025)
                 + fft_filter(noise(n), lo=1800, hi=6000) * np.exp(-t / 0.006) * 0.5)
    n = ns(0.16)
    t = tarr(n)
    S["hit"] = drive(sine(glide_freq(180, 70, n, 0.1), n) * np.exp(-t / 0.06)
                     + fft_filter(noise(n), lo=900, hi=3500) * np.exp(-t / 0.03) * 0.7, 1.8)
    S["dash"] = _whoosh(0.32, 250, 4000)
    n = ns(0.17)
    S["shoot"] = (_chirp(1500, 380, 0.17, "square") * 0.5 * env_perc(n, 0.08)
                  + fft_filter(noise(n), lo=2000) * env_perc(n, 0.02) * 0.3)
    n = ns(0.7)
    t = tarr(n)
    S["nova"] = (drive(sine(glide_freq(90, 40, n, 0.5), n) * np.exp(-t / 0.25), 2.0) * 0.8
                 + pad_to(_whoosh(0.6, 600, 6000) * 0.5, n)
                 + pad_to(bell(midi_hz(84), 0.1, 0.4) * 0.25, n))
    n = ns(0.9)
    t = tarr(n)
    S["ult"] = (drive(sine(glide_freq(70, 35, n, 0.7), n) * np.exp(-t / 0.35), 2.5) * 0.8
                + pad_to(_whoosh(0.8, 300, 7000) * 0.5, n)
                + pad_to(strum([midi_hz(m) for m in (64, 67, 71, 76)], 0.5, 0.02, brass) * 0.35, n))
    n = ns(1.3)
    t = tarr(n)
    S["hyper"] = (drive(sine(glide_freq(110, 28, n, 1.0), n) * np.exp(-t / 0.5), 3.0) * 0.8
                  + pad_to(fft_filter(noise(n), lo=200, hi=5000) * np.exp(-t / 0.35) * 0.5, n)
                  + pad_to(strum([midi_hz(m) for m in (60, 67, 72, 76, 79)], 0.8, 0.015, supersaw) * 0.45, n))
    S["hurt"] = mix(S["hit"] * 0.7, _bird_cry(1500, 0.18, True) * 0.5)
    S["coin"] = mix(_arp([83, 88], 0.07, lambda f, d: square_bl(f, ns(d + 0.15), 7) * env_perc(ns(d + 0.15), 0.08)) * 0.5)
    S["pickup"] = _chirp(700, 1800, 0.14, "sine") * env_perc(ns(0.14), 0.07)
    S["heal"] = reverb(_arp([72, 76, 79, 84], 0.08, lambda f, d: bell(f, d, 0.5)) * 0.5, 0.4, 0.3)
    n = ns(0.55)
    S["kill"] = mix(S["hit"], pad_to(_chirp(400, 1600, 0.25, "saw") * env_perc(ns(0.25), 0.12) * 0.4, n),
                    pad_to(np.concatenate([np.zeros(ns(0.12)), bell(midi_hz(88), 0.1, 0.4) * 0.5]), n))
    n = ns(0.8)
    t = tarr(n)
    S["death"] = mix(_bird_cry(1400, 0.45, True) * 0.6,
                     pad_to(np.concatenate([np.zeros(ns(0.35)), kick(0.4, 120, 40, 0.2)]), n) * 0.8)
    n = ns(0.6)
    t = tarr(n)
    S["zone"] = drive(sine(60 * (1 + 0.1 * np.sin(TAU * 8 * t)), n) * env_adsr(n, 0.05, 0.1, 0.8, 0.2), 2.5) * 0.6 + \
        fft_filter(noise(n), lo=100, hi=600) * env_adsr(n, 0.05, 0.1, 0.8, 0.2) * 0.4
    n = ns(0.36)
    t = tarr(n)
    S["warn"] = square_bl(np.where(t < 0.18, 880.0, 660.0), n, 7) * env_adsr(n, 0.005, 0.05, 0.8, 0.04) * 0.5
    n = ns(0.2)
    t = tarr(n)
    cr = np.zeros(n)
    for off in (0.0, 0.03, 0.07, 0.11):
        i = ns(off)
        m = ns(0.03)
        if i + m <= n:
            cr[i:i + m] += fft_filter(noise(m), lo=2000, hi=9000) * np.exp(-tarr(m) / 0.006)
    S["crack"] = cr
    n = ns(0.55)
    t = tarr(n)
    S["break"] = (fft_filter(noise(n), lo=200, hi=3000) * np.exp(-t / 0.12)
                  + pad_to(tom(90, 0.3), n) * 0.8 + pad_to(S["crack"], n) * 0.6)
    S["star"] = reverb(_arp([76, 79, 83, 88, 91], 0.07, lambda f, d: bell(f, d, 0.7)) * 0.5, 0.5, 0.35)
    S["level"] = reverb(_arp([67, 71, 74, 79, 83], 0.06, lambda f, d: square_bl(f, ns(d + 0.1), 9) *
                             env_perc(ns(d + 0.1), 0.09)) * 0.45, 0.3, 0.25)
    n = ns(2.2)
    t = tarr(n)
    S["evolve"] = reverb(mix(riser(1.6, 200, 8000) * 0.6,
                             np.concatenate([np.zeros(ns(1.5)), strum([midi_hz(m) for m in (60, 64, 67, 72, 76)],
                                                                      0.7, 0.01, supersaw)]) * 0.5), 0.6, 0.35)
    fan = []
    for i, (m, dd) in enumerate([(67, 0.14), (72, 0.14), (76, 0.14), (79, 0.55)]):
        fan.append(np.concatenate([np.zeros(ns(i * 0.15)), mix(*[brass(midi_hz(m + o), dd) for o in (0, -12)])]))
    S["fanfare"] = reverb(mix(*fan) * 0.5, 0.5, 0.3)
    vic = []
    for i, (m, dd) in enumerate([(72, 0.12), (72, 0.12), (72, 0.12), (76, 0.4), (74, 0.15), (77, 0.15), (79, 0.9)]):
        st0 = [0, 0.13, 0.26, 0.39, 0.85, 1.0, 1.15][i]
        vic.append(np.concatenate([np.zeros(ns(st0)), mix(brass(midi_hz(m), dd) * 0.6,
                                                          bell(midi_hz(m + 12), dd, 0.5) * 0.2)]))
    vic.append(np.concatenate([np.zeros(ns(1.15)), strum([midi_hz(m) for m in (55, 60, 64, 67)], 0.9, 0.01, pad)]))
    S["victory"] = reverb(mix(*vic) * 0.6, 0.6, 0.3)
    dfe = []
    for i, m in enumerate([62, 61, 60, 59]):
        dd = 0.35 if i < 3 else 1.1
        tone = brass(midi_hz(m - 12), dd)
        if i == 3:
            tt = tarr(len(tone))
            tone *= (1 + 0.35 * np.sin(TAU * 6 * tt))
        dfe.append(np.concatenate([np.zeros(ns(i * 0.4)), tone]))
    S["defeat"] = reverb(mix(*dfe) * 0.55, 0.5, 0.3)
    n = ns(0.7)
    hb = np.zeros(n)
    for off, g in ((0.0, 1.0), (0.18, 0.7)):
        th = sine(glide_freq(70, 45, ns(0.15), 0.1), ns(0.15)) * env_perc(ns(0.15), 0.05)
        i = ns(off)
        hb[i:i + len(th)] += th * g
    S["heartbeat"] = hb
    n = ns(0.45)
    t = tarr(n)
    S["egg_drop"] = (pad_to(tom(140, 0.3), n) + fft_filter(noise(n), lo=600, hi=3000) *
                     np.exp(-np.clip(t - 0.03, 0, None) / 0.12) * (t > 0.03) * 0.4)
    n = ns(0.9)
    t = tarr(n)
    S["shatter"] = (fft_filter(noise(n), lo=2500, hi=10000) * np.exp(-t / 0.15) * 0.6
                    + pad_to(_arp([84, 88, 91, 96], 0.05, lambda f, d: bell(f, d, 0.4)), n) * 0.4
                    + pad_to(S["crack"], n))
    n = ns(0.22)
    S["error"] = square_bl(110.0, n, 9) * env_adsr(n, 0.005, 0.05, 0.8, 0.05) * 0.4
    S["whoosh"] = _whoosh(0.45, 300, 2500, rise=False)
    n = ns(0.12)
    S["toast"] = _chirp(500, 900, 0.12) * env_perc(n, 0.05) * 0.5
    n = ns(0.3)
    S["buy"] = mix(S["coin"], pad_to(_chirp(900, 1400, 0.1) * 0.3, n))
    S["spawn"] = _whoosh(0.5, 2000, 300, rise=True) * 0.7
    S["meteor"] = _whoosh(0.6, 3000, 200, rise=False)
    S["zap"] = (fft_filter(noise(ns(0.25)), lo=1500, hi=8000) * env_perc(ns(0.25), 0.08)
                + _chirp(2500, 600, 0.25, "square") * 0.3)
    S["shield"] = reverb(_arp([60, 67, 72], 0.05, lambda f, d: organ(f, d + 0.1)) * 0.35, 0.3, 0.3)
    S["boss"] = mix(drive(sine(glide_freq(55, 35, ns(1.4), 1.2), ns(1.4)) *
                          env_adsr(ns(1.4), 0.05, 0.3, 0.7, 0.4), 2.5) * 0.7,
                    strum([midi_hz(m) for m in (40, 47, 52, 55)], 1.0, 0.03, brass) * 0.4)
    S["countdown"] = square_bl(660.0, ns(0.12), 9) * env_perc(ns(0.12), 0.05) * 0.4
    S["go"] = square_bl(990.0, ns(0.35), 9) * env_adsr(ns(0.35), 0.005, 0.05, 0.8, 0.1) * 0.45
    for k_ in list(S):
        S[k_] = fade_edges(norm(np.asarray(S[k_], dtype=np.float64), 0.85))
    return S


# ═══════════════════════════════════════════════════════════════════════════
#  ЗАПИСЬ / КЭШ
# ═══════════════════════════════════════════════════════════════════════════

def write_wav(path, x):
    x = np.clip(x, -1.0, 1.0)
    pcm = (x * 32767.0).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


MUSIC_TRACKS = ["menu", "shop", "battle0", "battle1", "battle2", "battle3"]


def track_layers(track):
    if track == "menu":
        return MENU_LAYERS
    if track == "shop":
        return SHOP_LAYERS
    return BATTLE_LAYERS


def music_file(track, layer):
    return f"mus_{track}_{layer}.wav"


def sfx_file(name):
    return f"sfx_{name}.wav"


SFX_NAMES = ["click", "hover", "flap", "peck", "hit", "dash", "shoot", "nova", "ult", "hyper",
             "hurt", "coin", "pickup", "heal", "kill", "death", "zone", "warn", "crack", "break",
             "star", "level", "evolve", "fanfare", "victory", "defeat", "heartbeat", "egg_drop",
             "shatter", "error", "whoosh", "toast", "buy", "spawn", "meteor", "zap", "shield",
             "boss", "countdown", "go"]


def manifest_path():
    return os.path.join(AUDIO_DIR, "manifest.json")


def needs_generation():
    try:
        with open(manifest_path(), "r", encoding="utf-8") as f:
            m = json.load(f)
        if m.get("version") != AUDIO_VERSION or m.get("sr") != SR:
            return True
        for fn in m.get("files", []):
            if not os.path.exists(os.path.join(AUDIO_DIR, fn)):
                return True
        return False
    except (OSError, ValueError):
        return True


def generate_all():
    """
    Генератор: синтезирует и пишет все файлы. yield (доля 0..1, подпись).
    """
    os.makedirs(AUDIO_DIR, exist_ok=True)
    files = []
    loops = {}
    jobs = [("sfx", None)] + [("music", tr) for tr in MUSIC_TRACKS]
    total = len(jobs)
    for i, (kind, tr) in enumerate(jobs):
        if kind == "sfx":
            yield i / total, "Синтез звуков: клевки, взмахи, взрывы…"
            bank = sfx_bank()
            for name in SFX_NAMES:
                fn = sfx_file(name)
                write_wav(os.path.join(AUDIO_DIR, fn), bank[name])
                files.append(fn)
        else:
            if tr == "menu":
                yield i / total, "Музыка меню: фонк, бас-соло…"
                layers, length = compose_menu()
            elif tr == "shop":
                yield i / total, "Музыка магазина: кантри-ферма…"
                layers, length = compose_shop()
            else:
                bi = int(tr[-1])
                yield i / total, f"Боевой трек {bi + 1}/4: «{BATTLE_TRACKS[bi]['name']}»…"
                layers, length = compose_battle(bi)
            loops[tr] = length
            for lname, arr in layers.items():
                fn = music_file(tr, lname)
                write_wav(os.path.join(AUDIO_DIR, fn), arr)
                files.append(fn)
    with open(manifest_path(), "w", encoding="utf-8") as f:
        json.dump({"version": AUDIO_VERSION, "sr": SR, "files": files, "loops": loops}, f)
    yield 1.0, "Звук готов"


# ═══════════════════════════════════════════════════════════════════════════
#  МЕНЕДЖЕР ЗВУКА (ursina.Audio)
# ═══════════════════════════════════════════════════════════════════════════

class AudioManager:
    """
    play(name) — SFX; play_music(track) — музыка со слоями;
    set_intensity(0..1) / set_climax(bool) — динамика боевых треков.
    """

    def __init__(self, settings):
        self.settings = settings
        self.enabled = True
        self.loops = {}
        self._last_play = {}
        self.track = None
        self.mode = None
        self.layers = []        # [{"name", "audio", "vol", "target"}]
        self.dying = []         # затухающие слои прошлого трека
        self.intensity = 0.0
        self.climax = False
        self.elapsed = 0.0
        self.heartbeat = False
        self._heart_t = 0.0
        self.duck = 1.0
        self._duck_t = 0.0
        self._Audio = None

    def load(self):
        try:
            with open(manifest_path(), "r", encoding="utf-8") as f:
                self.loops = json.load(f).get("loops", {})
        except (OSError, ValueError):
            self.loops = {}
        try:
            from ursina import Audio
            Audio.volume_multiplier = 1.0
            self._Audio = Audio
        except Exception:
            self.enabled = False

    def path(self, fn):
        return Path(os.path.join(AUDIO_DIR, fn))

    # ── громкость ─────────────────────────────────────────────────────────
    def sfx_volume(self):
        return float(self.settings.get("master", 0.8)) * float(self.settings.get("sfx", 0.8))

    def music_volume(self):
        return float(self.settings.get("master", 0.8)) * float(self.settings.get("music", 0.6))

    # ── SFX ───────────────────────────────────────────────────────────────
    def play(self, name, volume=1.0, pitch=1.0, var=0.04, min_gap=0.035):
        if not self.enabled or self._Audio is None:
            return None
        now = time.time()
        if now - self._last_play.get(name, 0.0) < min_gap:
            return None
        self._last_play[name] = now
        v = volume * self.sfx_volume()
        if v <= 0.001:
            return None
        p = pitch * (1.0 + random.uniform(-var, var))
        try:
            return self._Audio(self.path(sfx_file(name)), volume=v, pitch=p,
                               auto_destroy=True, group=None, eternal=True)
        except Exception:
            return None

    def duck_music(self, amount=0.35, dur=1.2):
        """Приглушить музыку (фанфары, вылупление)."""
        self.duck = amount
        self._duck_t = dur

    # ── музыка ────────────────────────────────────────────────────────────
    def play_music(self, track, restart=False):
        if not self.enabled or self._Audio is None:
            self.track = track
            return
        if track == self.track and not restart:
            return
        self.stop_music()
        self.track = track
        self.mode = "menu" if track == "menu" else ("shop" if track == "shop" else "battle")
        self.elapsed = 0.0
        self.climax = False
        self.layers = []
        for lname in track_layers(track):
            try:
                a = self._Audio(self.path(music_file(track, lname)), volume=0.0, loop=True,
                                autoplay=True, group=None, eternal=True)
            except Exception:
                a = None
            self.layers.append({"name": lname, "audio": a, "vol": 0.0, "target": 0.0})

    def stop_music(self):
        for L in self.layers:
            if L["audio"] is not None:
                self.dying.append(L)
        self.layers = []
        self.track = None

    def set_intensity(self, x):
        self.intensity = D.clamp(float(x), 0.0, 1.0)

    def set_climax(self, on):
        self.climax = bool(on)

    def set_heartbeat(self, on):
        self.heartbeat = bool(on)

    @staticmethod
    def pick_battle_track(last):
        choices = [i for i in range(len(BATTLE_TRACKS)) if i != last]
        return random.choice(choices)

    def battle_track_name(self):
        if self.track and self.track.startswith("battle"):
            return BATTLE_TRACKS[int(self.track[-1])]["name"]
        return ""

    def _targets(self):
        n = len(self.layers)
        if self.mode == "menu":
            loop = self.loops.get("menu", MENU_BARS * 4 * 60.0 / MENU_BPM)
            unlocked = 1 + int(self.elapsed / max(loop, 0.1))
            return [1.0 if i < unlocked else 0.0 for i in range(n)]
        if self.mode == "shop":
            loop = self.loops.get("shop", 8 * 4 * 60.0 / SHOP_BPM)
            unlocked = 3 + int(self.elapsed / max(loop, 0.1)) * 2
            return [1.0 if i < unlocked else 0.0 for i in range(n)]
        out = []
        x = 1.0 if self.climax else self.intensity
        for L in self.layers:
            if L["name"] == "climax":
                out.append(1.0 if self.climax else 0.0)
            else:
                out.append(1.0 if x >= BATTLE_THRESHOLDS[L["name"]] else 0.0)
        return out

    def update(self, dt):
        if not self.enabled:
            return
        self.elapsed += dt
        if self._duck_t > 0:
            self._duck_t -= dt
            if self._duck_t <= 0:
                self._duck_t = 0
        else:
            self.duck = min(1.0, self.duck + dt * 0.8)
        mv = self.music_volume() * self.duck
        targets = self._targets()
        rate = 0.9 if self.mode != "menu" else 0.6
        for L, tgt in zip(self.layers, targets):
            L["target"] = tgt
            if L["vol"] < tgt:
                L["vol"] = min(tgt, L["vol"] + dt * rate)
            elif L["vol"] > tgt:
                L["vol"] = max(tgt, L["vol"] - dt * rate * 0.7)
            if L["audio"] is not None:
                try:
                    L["audio"].volume = L["vol"] * mv
                except Exception:
                    pass
        alive = []
        for L in self.dying:
            L["vol"] -= dt * 1.5
            if L["vol"] <= 0:
                try:
                    L["audio"].stop(destroy=True)
                except Exception:
                    pass
            else:
                try:
                    L["audio"].volume = L["vol"] * mv
                except Exception:
                    pass
                alive.append(L)
        self.dying = alive
        if self.heartbeat:
            self._heart_t -= dt
            if self._heart_t <= 0:
                self._heart_t = 0.85
                self.play("heartbeat", 0.9, var=0.0)

    def active_layers(self):
        return [L["name"] for L in self.layers if L["vol"] > 0.05]


if __name__ == "__main__":
    t0 = time.time()
    for frac, label in generate_all():
        print(f"{frac * 100:5.1f}%  {label}  ({time.time() - t0:.1f} c)")
    total = sum(os.path.getsize(os.path.join(AUDIO_DIR, f)) for f in os.listdir(AUDIO_DIR))
    print(f"Готово за {time.time() - t0:.1f} с, {total / 1e6:.1f} МБ")
