# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.10 — audio.py
Весь звук синтезируется numpy-ом и при первом запуске пишется в .wav в папку audio/
(дальше — из кэша). Проигрывание — напрямую через Panda3D, с пулами голосов.

Музыка:
  • menu    — энергичный фонк: соло 808 во вступлении, новый слой каждые 6 тактов
  • shop    — кантри-ферма
  • battle0..9 — 10 боевых треков в разных жанрах: фонк-фанк, транс, трэп, драм-н-бейс,
      хардстайл, рок, дабстеп, синтвейв, чиптюн, фолк-панк. Два последних трека
      в следующем бою не повторяются.
      слои: core → slap → cowbell → pads → extra → counter (+ climax)
  • hatch_1..6 — джинглы вылупления: чем реже птица, тем длиннее и мощнее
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
AUDIO_VERSION = 6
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
#  БОЕВЫЕ ТРЕКИ (10)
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
    # ── v3.10: новые жанры (поле style), хук — по тактам, контр-мелодия — на 4 такта
    {
        "name": "Хардкор над гнездом", "genre": "хардстайл", "style": "hardstyle",
        "bpm": 150, "root": 41, "scale": "minor", "prog": [0, 0, 5, 5, 3, 3, 4, 4],
        "kick":  "x...x...x...x...", "snare": "....x.......x...", "hat": "..x...x...x...x.",
        "hook": [(0, 3, 4), (3, 3, 2), (6, 2, 0), (8, 6, 2), (14, 2, 4)],
        "counter": [(0, 4, 7), (4, 4, 9), (8, 8, 11), (16, 4, 9), (20, 4, 7), (24, 8, 6),
                    (32, 4, 7), (36, 4, 9), (40, 8, 12), (48, 4, 11), (52, 4, 9), (56, 8, 7)],
    },
    {
        "name": "Гитарный налёт", "genre": "рок", "style": "rock",
        "bpm": 172, "root": 40, "scale": "minor", "prog": [0, 0, 5, 5, 3, 3, 6, 6],
        "kick":  "x.....x.x.......", "snare": "....x.......x...", "hat": "x.x.x.x.x.x.x.x.",
        "cow":   [(0, 0), (2, 0), (3, 2), (6, 4), (8, 0), (10, 3), (12, 2), (14, 1)],
        "hook": [(0, 6, 0), (8, 4, 3), (12, 4, 4)],
        "counter": [(0, 2, 7), (2, 2, 9), (4, 4, 11), (8, 2, 12), (10, 2, 11), (12, 4, 9),
                    (16, 6, 7), (22, 2, 9), (24, 8, 11),
                    (32, 2, 12), (34, 2, 14), (36, 4, 12), (40, 4, 11), (44, 4, 9), (48, 8, 11), (56, 8, 7)],
    },
    {
        "name": "Голубиный дабстеп", "genre": "дабстеп", "style": "dubstep",
        "bpm": 140, "root": 38, "scale": "phrygian", "prog": [0, 0, 1, 1, 0, 0, 6, 6],
        "kick":  "x.........x.....", "snare": "........x.......", "hat": "x...x...x...x.o.",
        "cow":   [(0, 7), (3, 8), (6, 7), (10, 4), (12, 7)],
        "hook": [(0, 2, 0), (4, 2, 1), (8, 2, 0), (12, 4, 3)],
        "counter": [(0, 6, 7), (6, 2, 8), (8, 8, 7), (16, 4, 4), (20, 4, 5), (24, 8, 4),
                    (32, 6, 7), (38, 2, 8), (40, 8, 10), (48, 4, 8), (52, 4, 7), (56, 8, 4)],
    },
    {
        "name": "Закат над Магистральском", "genre": "синтвейв", "style": "synthwave",
        "bpm": 108, "root": 45, "scale": "minor", "prog": [0, 0, 5, 5, 3, 3, 6, 6],
        "kick":  "x...x...x...x...", "snare": "....x.......x...", "hat": "x.xxx.xxx.xxx.xx",
        "hook": [(0, 8, 4), (8, 4, 2), (12, 4, 3)],
        "counter": [(0, 3, 9), (3, 3, 11), (6, 2, 12), (8, 8, 11), (16, 3, 9), (19, 3, 7),
                    (22, 2, 6), (24, 8, 7),
                    (32, 3, 9), (35, 3, 11), (38, 2, 12), (40, 8, 14), (48, 4, 12), (52, 4, 11), (56, 8, 9)],
    },
    {
        "name": "8-битная потасовка", "genre": "чиптюн", "style": "chip",
        "bpm": 160, "root": 48, "scale": "major", "prog": [0, 0, 5, 5, 3, 3, 4, 4],
        "kick":  "x.....x...x.....", "snare": "....x.......x...", "hat": "x.x.x.x.x.x.x.x.",
        "hook": [(0, 2, 4), (2, 2, 4), (4, 2, 5), (6, 2, 7), (8, 4, 7), (12, 2, 5), (14, 2, 4)],
        "counter": [(0, 4, 2), (4, 4, 4), (8, 8, 5), (16, 4, 4), (20, 4, 2), (24, 8, 0),
                    (32, 4, 2), (36, 4, 4), (40, 8, 7), (48, 4, 5), (52, 4, 4), (56, 8, 2)],
    },
    {
        "name": "Балалаечный погром", "genre": "фолк-панк", "style": "folk",
        "bpm": 176, "root": 45, "scale": "harm", "prog": [0, 0, 3, 3, 4, 4, 0, 0],
        "kick":  "x...x...x...x...", "snare": "..x...x...x...x.", "hat": "x...x...x...x...",
        "cow":   [(0, 7), (2, 9), (4, 11), (6, 9), (8, 7), (10, 6), (12, 4), (14, 6)],
        "hook": [(0, 2, 4), (2, 2, 3), (4, 2, 2), (6, 2, 1), (8, 6, 0), (14, 2, 1)],
        "counter": [(0, 2, 7), (2, 2, 8), (4, 4, 9), (8, 2, 11), (10, 2, 9), (12, 4, 8),
                    (16, 8, 7), (24, 4, 6), (28, 4, 4),
                    (32, 2, 7), (34, 2, 8), (36, 4, 9), (40, 4, 11), (44, 4, 12), (48, 8, 11), (56, 8, 7)],
    },
]
for _i, _g in enumerate(("фонк-фанк", "транс", "трэп", "драм-н-бейс")):
    BATTLE_TRACKS[_i].setdefault("genre", _g)

BATTLE_LAYERS = ["core", "slap", "cowbell", "pads", "extra", "counter", "climax"]
BATTLE_PEAKS = {"core": 0.55, "slap": 0.36, "cowbell": 0.24, "pads": 0.24,
                "extra": 0.30, "counter": 0.26, "climax": 0.32}
BATTLE_THRESHOLDS = {"core": -1.0, "slap": 0.12, "cowbell": 0.28, "pads": 0.42,
                     "extra": 0.56, "counter": 0.72, "climax": 99.0}


def compose_battle(idx):
    """Вернуть {слой: np.array} для боевого трека idx и длину лупа (сек)."""
    tr = BATTLE_TRACKS[idx]
    if tr.get("style"):
        return compose_battle_style(tr, idx)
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
#  v3.10: ИНСТРУМЕНТЫ НОВЫХ ЖАНРОВ
# ═══════════════════════════════════════════════════════════════════════════

def kick_hard(f0=210.0):
    """Хардстайл-бочка: длинный хвост с питч-дропом и перегрузом."""
    n = ns(0.5)
    t = tarr(n)
    f = 52 + (f0 - 52) * np.exp(-t * 22.0)
    y = np.sin(phase_of(f, n)) * np.exp(-t / 0.3)
    y = drive(y * 2.2, 3.5)
    y = fft_filter(y, hi=4200)
    c = fft_filter(noise(n), lo=2000) * np.exp(-t / 0.003) * 0.5
    return norm(y + c, 1.0)


def snare_gated(tone=180.0):
    """Гейтованный «восьмидесятный» малый: длинный шум, резко обрезанный."""
    n = ns(0.36)
    t = tarr(n)
    body = np.sin(TAU * tone * t) * np.exp(-t / 0.06)
    nz = fft_filter(noise(n), lo=900, hi=7500) * 0.9
    gate = np.where(t < 0.26, 1.0, np.clip(1 - (t - 0.26) / 0.03, 0, 1))
    y = (body * 0.6 + nz) * gate * (0.55 + 0.45 * np.exp(-t / 0.08))
    return reverb(y, 0.5, 0.35)


def _crush(y, bits=4):
    q = float(2 ** (bits - 1))
    return np.round(y * q) / q


def pulse(f, dur, duty=0.25, vib=0.0):
    """Импульсная волна «как у старых консолей»."""
    n = ns(dur + 0.02)
    fr = vibrato_freq(f, n, 6.0, vib, 0.1) if vib else f
    ph = (phase_of(fr, n) / TAU) % 1.0
    y = np.where(ph < duty, 1.0, -1.0)
    y = fft_filter(y, hi=9000)
    return _crush(y * env_adsr(n, 0.002, 0.05, 0.85, 0.02, gate=dur), 5)


def chip_tri(f, dur):
    n = ns(dur + 0.01)
    y = _crush(tri(f, n), 4)
    return y * env_adsr(n, 0.001, 0.02, 0.9, 0.01, gate=dur)


def chip_kick():
    n = ns(0.16)
    t = tarr(n)
    f = 60 + 300 * np.exp(-t * 40)
    return _crush(tri(f, n) * np.exp(-t / 0.07), 4)


def chip_noise(dur=0.12, hi=True):
    n = ns(dur)
    t = tarr(n)
    step = 3 if hi else 9
    nz = np.repeat(noise(n // step + 1), step)[:n]
    return _crush(nz * np.exp(-t / (dur * 0.35)), 3)


def wobble(f, dur, rate):
    """Дабстеп-«воблер»: пила+квадрат через фильтр, который качает LFO."""
    n = ns(dur + 0.04)
    t = tarr(n)
    y = saw_bl(f, n, 30) * 0.6 + square_bl(f * 1.005, n, 18) * 0.4 + np.sin(phase_of(f / 2, n)) * 0.5
    lfo = 0.5 - 0.5 * np.cos(TAU * rate * t)
    y = sweep_filter(y, lfo ** 1.5, 220.0, 3800.0)
    return drive(y * env_adsr(n, 0.005, 0.05, 0.9, 0.04, gate=dur), 2.4)


def power_chord(f, dur, mute=False):
    """Перегруженный «пауэр-аккорд» (тоника + квинта + октава)."""
    n = ns(dur + (0.05 if mute else 0.25))
    t = tarr(n)
    y = saw_bl(f, n, 24) + saw_bl(f * 1.4983, n, 20) * 0.8 + saw_bl(f * 2.003, n, 16) * 0.5
    y = drive(y * 1.4, 4.0)
    if mute:
        y = fft_filter(y, lo=80, hi=1400) * np.exp(-t / 0.07)
    else:
        y = fft_filter(y, lo=80, hi=3200) * env_adsr(n, 0.004, 0.3, 0.75, 0.2, gate=dur)
    return y


def gtr_lead(f, dur):
    n = ns(dur + 0.15)
    t = tarr(n)
    fr = vibrato_freq(f, n, 5.8, 0.35, 0.18) * (1 + 0.01 * np.exp(-t * 40))
    y = saw_bl(fr, n, 26) + square_bl(fr * 2, n, 10) * 0.2
    y = drive(y * 1.2, 5.0)
    return fft_filter(y, lo=200, hi=3600) * env_adsr(n, 0.006, 0.15, 0.85, 0.12, gate=dur)


def accordion(f, dur):
    n = ns(dur + 0.08)
    t = tarr(n)
    y = np.zeros(n)
    for det in (-0.08, 0.08):
        fr = f * 2 ** (det / 12)
        ph = phase_of(fr, n)
        y += square_bl(fr, n, 12, ph) * 0.5 + saw_bl(fr * 2, n, 10, ph * 2) * 0.25
    y = fft_filter(y, lo=180, hi=3200) * (1 + 0.12 * np.sin(TAU * 5.5 * t))
    return y * env_adsr(n, 0.03, 0.08, 0.85, 0.06, gate=dur) * 0.5


def balalaika(f, dur, rate=14.0):
    """Тремоло щипками — как балалайка."""
    n = ns(dur + 0.3)
    out = np.zeros(n)
    k = max(1, int(dur * rate))
    for i in range(k):
        s = pluck(f, 0.1, bright=1.3, decay=0.18) * (0.75 + 0.25 * (i % 2))
        i0 = ns(i / rate)
        m = min(len(s), n - i0)
        if m > 0:
            out[i0:i0 + m] += s[:m]
    return out


def offbass(f, dur):
    """Хардстайл/транс-бас на офф-битах."""
    n = ns(dur + 0.03)
    t = tarr(n)
    y = saw_bl(f, n, 26) + saw_bl(f * 1.007, n, 26)
    y = sweep_filter(y, np.exp(-t / 0.06), 300.0, 2600.0)
    return drive(y * env_adsr(n, 0.003, 0.08, 0.6, 0.03, gate=dur), 1.8)


def octbass(f, dur):
    """Синтвейв-бас: пила с мягким фильтром."""
    n = ns(dur + 0.03)
    t = tarr(n)
    y = saw_bl(f, n, 24) * 0.8 + square_bl(f, n, 12) * 0.3
    y = sweep_filter(y, np.exp(-t / 0.12), 260.0, 1800.0)
    return y * env_adsr(n, 0.004, 0.1, 0.7, 0.04, gate=dur)


def tuba(f, dur):
    n = ns(dur + 0.05)
    t = tarr(n)
    y = np.sin(phase_of(f, n)) + 0.5 * np.sin(phase_of(f * 2, n)) + 0.25 * saw_bl(f, n, 6)
    return drive(y * env_adsr(n, 0.02, 0.1, 0.7, 0.05, gate=dur) * (1 - 0.3 * np.exp(-t / 0.05)), 1.3)


def compose_battle_style(tr, idx):
    """Новые жанры: хардстайл, рок, дабстеп, синтвейв, чиптюн, фолк-панк. Те же слои, что у классики."""
    style = tr["style"]
    bpm, root, scale = tr["bpm"], tr["root"], tr["scale"]
    beat = 60.0 / bpm
    st = beat / 4.0
    bars = 8
    length = bars * 4 * beat
    L = {name: Loop(length) for name in BATTLE_LAYERS}
    # ── ударные набора
    if style == "chip":
        K, S, H, OH = chip_kick(), chip_noise(0.14, False), chip_noise(0.04, True), chip_noise(0.14, True)
        CR = chip_noise(0.6, True)
    else:
        K = kick_hard() if style == "hardstyle" else kick(f0=140 if style == "dubstep" else 160,
                                                          decay=0.32 if style == "dubstep" else 0.24)
        S = snare_gated() if style == "synthwave" else snare(tone=185, decay=0.16 if style == "rock" else 0.13)
        H, OH, CR = hat(), hat(open_=True), crash()
    CL = clap()
    chord_cache = {}

    def nh(m):
        return midi_hz(m)

    for bar in range(bars):
        b0 = bar * 4 * beat
        deg = tr["prog"][bar]
        croot = sn(root, scale, deg)
        ch = chord(root, scale, deg, 3, octave=1)
        # ── core
        for i, _ in pat(tr["kick"]):
            L["core"].add(K, b0 + i * st, 1.0 if style != "hardstyle" else 0.9)
        for i, _ in pat(tr["snare"]):
            L["core"].add(S, b0 + i * st, 0.85)
            if style in ("hardstyle", "dubstep"):
                L["core"].add(CL, b0 + i * st, 0.6)
        for i, c in pat(tr["hat"]):
            L["core"].add(OH if c == "o" else H, b0 + i * st, 0.3 if i % 4 else 0.42)
        if style in ("rock", "synthwave", "folk") and bar % 4 == 0:
            L["core"].add(CR, b0, 0.55)
        if style not in ("hardstyle", "chip"):
            for i, _ in pat(tr["kick"]):
                L["core"].add(subbass(nh(croot - 12), st * 2.5), b0 + i * st, 0.45)
        # ── «slap»: бас жанра
        if style == "hardstyle":
            for i in (2, 6, 10, 14):
                L["slap"].add(offbass(nh(croot - 12), st * 1.6), b0 + i * st, 1.0)
        elif style == "rock":
            for i, _ in pat("xx.xxx.xxx.xxx.x"):
                L["slap"].add(power_chord(nh(croot - 12), st * 0.9, mute=True), b0 + i * st, 0.9)
        elif style == "dubstep":
            rates = (2.0 / beat, 3.0 / beat, 1.0 / beat, 4.0 / beat)
            for j, (i, ln) in enumerate(((0, 6), (6, 2), (8, 4), (12, 4))):
                L["slap"].add(wobble(nh(croot - 12), ln * st * 0.98, rates[(j + bar) % 4]), b0 + i * st, 1.0)
        elif style == "synthwave":
            for j in range(8):
                L["slap"].add(octbass(nh(croot - 12 + (12 if j % 2 else 0)), st * 1.7), b0 + j * 2 * st, 1.0)
        elif style == "chip":
            for j in range(8):
                m = croot - 12 + (7 if j % 4 == 2 else 0) + (12 if j % 4 == 3 else 0)
                L["slap"].add(chip_tri(nh(m), st * 1.8), b0 + j * 2 * st, 1.0)
        else:  # folk: «умпа» туба
            for j in range(4):
                m = croot - 12 + (7 if j % 2 else 0)
                L["slap"].add(tuba(nh(m), beat * 0.45), b0 + j * beat, 1.0)
        # ── «cowbell»: ритм-рифф жанра
        if style in ("hardstyle", "synthwave"):
            order = [0, 1, 2, 1, 2, 0, 1, 2] if style == "synthwave" else [0, 2, 1, 2]
            for j in range(16):
                m = ch[order[j % len(order)]] + (12 if style == "synthwave" else 24)
                snd = pluck(nh(m), st, bright=1.3, decay=0.25) if style == "synthwave" else supersaw(nh(m), st * 0.5)
                L["cowbell"].add(snd, b0 + j * st, 0.6 if style == "synthwave" else 0.35)
        elif style == "chip":
            for j in range(32):
                m = ch[j % 3] + 24
                L["cowbell"].add(pulse(nh(m), st * 0.45, 0.125), b0 + j * st * 0.5, 0.45)
        elif style == "folk":
            for i, d in tr["cow"]:
                L["cowbell"].add(balalaika(nh(sn(root, scale, deg + d) + 12), st * 1.9), b0 + i * st, 0.55)
        else:
            for i, d in tr["cow"]:
                m = sn(root, scale, deg + d) + 12
                snd = gtr_lead(nh(m), st * 1.2) if style == "rock" else bell(nh(m + 12), st, 0.4)
                L["cowbell"].add(snd, b0 + i * st, 0.45 if style == "rock" else 0.5)
        # ── pads
        if style == "folk":
            for i in (2, 6, 10, 14):
                for m in ch:
                    L["pads"].add(accordion(nh(m), st * 1.3), b0 + i * st, 0.45)
        elif style == "chip":
            if bar % 2 == 0:
                for m in ch:
                    L["pads"].add(pulse(nh(m), 8 * beat - 0.05, 0.5) * 0.35, b0, 0.5)
        elif style == "rock":
            if bar % 2 == 0:
                for m in ch:
                    L["pads"].add(organ(nh(m), 8 * beat - 0.1), b0, 0.35)
        elif bar % 2 == 0:
            for m in chord(root, scale, deg, 4, octave=1):
                L["pads"].add(pad(nh(m), 8 * beat - 0.1, bright=2400 if style == "synthwave" else 1400), b0, 0.5)
        # ── extra: главный хук
        for i, ln, d in tr["hook"]:
            m = sn(root, scale, deg + d) + 24
            dur = ln * st * 0.92
            if style == "hardstyle":
                snd = supersaw(nh(m), dur, bright=7000)
            elif style == "rock":
                snd = power_chord(nh(m - 24), dur)
            elif style == "dubstep":
                snd = vox(nh(m - 12), dur, vowel=(i // 4) % 3)
            elif style == "synthwave":
                snd = brass(nh(m - 12), dur)
            elif style == "chip":
                snd = pulse(nh(m), dur, 0.25, vib=0.25)
            else:
                snd = fiddle(nh(m), dur)
            L["extra"].add(snd, b0 + i * st, 0.5)
        # ── climax
        if bar % 4 == 0:
            L["climax"].add(CR, b0, 0.8)
        for j in range(0, 16, 2):
            L["climax"].add(K, b0 + j * st, 0.3)
        if bar == bars - 1:
            for j in range(16):
                L["climax"].add(S, b0 + j * st, 0.2 + 0.5 * j / 15)
            L["climax"].add(riser(4 * beat), b0, 0.5)
    # ── counter: контр-мелодия на 4 такта, дважды
    for rep in range(2):
        r0 = rep * 16 * beat
        for i, ln, d in tr["counter"]:
            m = sn(root, scale, d) + 12 + (12 if (rep == 1 and i >= 48) else 0)
            dur = ln * st * 0.95
            if style == "rock":
                snd = gtr_lead(midi_hz(m + 12), dur)
            elif style == "chip":
                snd = pulse(midi_hz(m + 12), dur, 0.5, vib=0.2)
            elif style == "folk":
                snd = accordion(midi_hz(m + 12), dur)
            elif style == "hardstyle":
                snd = supersaw(midi_hz(m + 12), dur, bright=6000)
            else:
                snd = lead_sq(midi_hz(m + 12), dur)
            L["counter"].add(snd, r0 + i * st, 0.55)
    if style in ("synthwave", "dubstep", "hardstyle"):
        L["counter"].buf = delay_fx(L["counter"].buf, beat * 0.75, 0.35, 0.3)
        L["cowbell"].buf = delay_fx(L["cowbell"].buf, beat * 0.5, 0.3, 0.2)
    if style != "chip":
        L["extra"].buf = reverb(L["extra"].buf, 0.35, 0.22)
        L["pads"].buf = reverb(L["pads"].buf, 0.5, 0.3)
    del chord_cache
    # у импульсных волн чиптюна громкость «плотнее» — ужимаем, чтобы микс был ровным
    trim = {"core": 1.0, "slap": 0.7, "climax": 1.0} if style == "chip" else {}
    return {name: L[name].out(BATTLE_PEAKS[name] * trim.get(name, 0.5 if style == "chip" else 1.0))
            for name in BATTLE_LAYERS}, length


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


def hatch_jingle(r):
    """Музыка вылупления: чем реже птица (1…6), тем длиннее и мощнее."""
    r = int(max(1, min(6, r)))
    if r == 1:
        y = _arp([72, 76, 79], 0.09, lambda f, d: pluck(f, d, 1.1, 0.4))
        return mix(y, np.concatenate([np.zeros(ns(0.27)), bell(midi_hz(84), 0.3, 0.5) * 0.4]))
    if r == 2:
        y = _arp([67, 72, 76, 79], 0.08, lambda f, d: pluck(f, d, 1.2, 0.45))
        tail = mix(*[bell(midi_hz(m), 0.4, 0.7) * 0.35 for m in (79, 84, 88)])
        return mix(y, np.concatenate([np.zeros(ns(0.32)), tail]))
    if r == 3:
        up = _arp([60, 64, 67, 72, 76, 79, 84, 88], 0.06, lambda f, d: pluck(f, d, 1.3, 0.5), gain_decay=0.98)
        n = ns(1.6)
        t = tarr(n)
        shimmer = fft_filter(noise(n), lo=5000, hi=11000) * np.exp(-t / 0.6) * 0.12
        chord_ = mix(*[bell(midi_hz(m), 0.8, 1.0) * 0.3 for m in (84, 88, 91)])
        return mix(up, shimmer, np.concatenate([np.zeros(ns(0.48)), chord_]))
    beat = 0.16 if r < 6 else 0.18
    parts = []

    def at(snd, tt, g=1.0):
        parts.append(np.concatenate([np.zeros(ns(tt)), snd * g]))

    if r == 4:
        # эпическая: «та-та-таам» медью и литавры
        for i, m in enumerate((67, 67, 67)):
            at(brass(midi_hz(m), beat * 0.6), i * beat * 0.66, 0.7)
        at(mix(*[brass(midi_hz(m), beat * 5) for m in (72, 76, 79)]), beat * 2, 0.6)
        at(tom(90, 0.5), 0.0, 0.6)
        at(tom(70, 0.6), beat * 2, 0.9)
        at(crash(1.4), beat * 2, 0.5)
        at(mix(*[bell(midi_hz(m), 0.6, 0.9) for m in (84, 88, 91, 96)]) * 0.25, beat * 2.5)
        return mix(*parts)
    if r == 5:
        # легендарная: оркестровый удар, восходящая медь, хор и колокольчики
        hit = mix(*[strings(midi_hz(m), 0.5, attack=0.01, release=0.3) for m in (48, 55, 60, 64, 67)])
        at(hit, 0.0, 0.8)
        at(kick(f0=120, decay=0.5), 0.0, 0.9)
        at(crash(1.8), 0.0, 0.6)
        for i, m in enumerate((67, 69, 71, 72)):
            at(brass(midi_hz(m), beat * 0.9), 0.35 + i * beat, 0.6)
        at(mix(*[brass(midi_hz(m), 1.6) for m in (72, 76, 79, 84)]), 0.35 + 4 * beat, 0.55)
        at(mix(*[vox(midi_hz(m), 1.8, vowel=0) for m in (60, 64, 67, 72)]), 0.35 + 4 * beat, 0.45)
        at(_arp([84, 88, 91, 96, 100], 0.07, lambda f, d: bell(f, d, 0.6)) * 0.4, 0.35 + 4 * beat)
        at(crash(2.0), 0.35 + 4 * beat, 0.5)
        return reverb(mix(*parts), 0.45, 0.25)
    # мифическая: гул, нарастающий хор, литаврная дробь, медь из минора в мажор, каскад колоколов
    n = ns(1.4)
    t = tarr(n)
    boom = drive(np.sin(phase_of(glide_freq(70, 32, n, 1.2), n)) * np.exp(-t / 0.7), 2.0)
    at(boom, 0.0, 0.9)
    swell = mix(*[vox(midi_hz(m), 1.4, vowel=1) for m in (45, 52, 57, 60)])
    at(swell * np.linspace(0.15, 1.0, len(swell)), 0.1, 0.45)
    for j in range(14):
        at(tom(80 + j * 2, 0.25), 0.2 + j * 0.07, 0.25 + j * 0.04)
    at(riser(1.2), 0.1, 0.35)
    for i, m in enumerate((57, 60, 64)):
        at(brass(midi_hz(m), beat * 0.9), 1.25 + i * beat, 0.6)
    t2 = 1.25 + 3 * beat
    at(mix(*[brass(midi_hz(m), 2.2) for m in (57, 61, 64, 69)]), t2, 0.6)
    at(mix(*[strings(midi_hz(m), 2.2, attack=0.05, release=0.6) for m in (45, 57, 61, 64, 69, 73)]), t2, 0.55)
    at(mix(*[vox(midi_hz(m), 2.4, vowel=0) for m in (57, 61, 64, 69)]), t2, 0.5)
    at(kick(f0=110, decay=0.6), t2, 1.0)
    at(crash(2.4), t2, 0.7)
    at(_arp([81, 85, 88, 93, 97, 100, 105], 0.06, lambda f, d: bell(f, d, 0.8)) * 0.45, t2 + 0.1)
    return reverb(mix(*parts), 0.55, 0.3)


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
    for r_ in range(1, 7):
        S[f"hatch{r_}"] = hatch_jingle(r_)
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


MUSIC_TRACKS = ["menu", "shop"] + [f"battle{i}" for i in range(len(BATTLE_TRACKS))]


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
             "boss", "countdown", "go", "hatch1", "hatch2", "hatch3", "hatch4", "hatch5", "hatch6"]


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
                bi = int(tr[6:])
                yield i / total, (f"Боевой трек {bi + 1}/{len(BATTLE_TRACKS)}: «{BATTLE_TRACKS[bi]['name']}» "
                                  f"({BATTLE_TRACKS[bi]['genre']})…")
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
#  МЕНЕДЖЕР ЗВУКА (Panda3D напрямую, пулы голосов)
# ═══════════════════════════════════════════════════════════════════════════

class AudioManager:
    """
    play(name) — SFX; play_music(track) — музыка со слоями;
    set_intensity(0..1) / set_climax(bool) — динамика боевых треков.

    v3.10: звук идёт напрямую через Panda3D, без ursina.Audio. Раньше каждый
    звук создавал сущность сцены, которая из-за флага eternal никогда не
    удалялась: за минуту боя их набегали тысячи, и игра (и меню) тормозили всё
    сильнее. Теперь все SFX загружаются один раз в пулы «голосов»: проиграть
    звук — это выбрать свободный голос и нажать play, без файлов и объектов.
    """

    VOICES = 3
    VOICES_BUSY = {"hit": 6, "peck": 6, "flap": 6, "hover": 4, "click": 4, "hurt": 5, "shoot": 5,
                   "dash": 4, "crack": 4, "pickup": 4, "coin": 4,
                   "hatch1": 1, "hatch2": 1, "hatch3": 1, "hatch4": 1, "hatch5": 1, "hatch6": 1}
    MAX_CONCURRENT = 28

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
        self.mgr = None
        self.pool = {}          # имя -> [голоса]
        self._rr = {}           # имя -> индекс следующего голоса
        self._PLAYING = 2

    def load(self):
        try:
            with open(manifest_path(), "r", encoding="utf-8") as f:
                self.loops = json.load(f).get("loops", {})
        except (OSError, ValueError):
            self.loops = {}
        try:
            from panda3d.core import AudioManager as PandaAudioManager, AudioSound, loadPrcFileData
            # музыка целиком в памяти: никакого чтения с диска посреди боя
            loadPrcFileData("", "audio-preload-threshold 67108864")
            loadPrcFileData("", "audio-cache-limit 256")
            mgr = PandaAudioManager.createAudioManager()
            if mgr is None or not mgr.isValid():
                self.enabled = False
                return
            try:
                mgr.setConcurrentSoundLimit(self.MAX_CONCURRENT + 12)
            except Exception:
                pass
            self.mgr = mgr
            self._PLAYING = AudioSound.PLAYING
        except Exception:
            self.enabled = False
            return
        for name in SFX_NAMES:
            n = self.VOICES_BUSY.get(name, self.VOICES)
            voices = []
            for _ in range(n):
                s = self._sound(sfx_file(name))
                if s is None:
                    break
                voices.append(s)
            if voices:
                self.pool[name] = voices
                self._rr[name] = 0

    def _sound(self, fn):
        try:
            from panda3d.core import Filename
            s = self.mgr.getSound(Filename.fromOsSpecific(os.path.join(AUDIO_DIR, fn)), False)
            if s is None or s.length() <= 0:
                return None
            return s
        except Exception:
            return None

    def path(self, fn):
        return Path(os.path.join(AUDIO_DIR, fn))

    # ── громкость ─────────────────────────────────────────────────────────
    def sfx_volume(self):
        return float(self.settings.get("master", 0.8)) * float(self.settings.get("sfx", 0.8))

    def music_volume(self):
        return float(self.settings.get("master", 0.8)) * float(self.settings.get("music", 0.6))

    # ── SFX ───────────────────────────────────────────────────────────────
    def play(self, name, volume=1.0, pitch=1.0, var=0.04, min_gap=0.035):
        if not self.enabled:
            return None
        voices = self.pool.get(name)
        if not voices:
            return None
        now = time.time()
        if now - self._last_play.get(name, 0.0) < min_gap:
            return None
        self._last_play[name] = now
        v = volume * self.sfx_volume()
        if v <= 0.001:
            return None
        # свободный голос; если все заняты — перехватить самый старый
        i0 = self._rr[name]
        n = len(voices)
        snd = None
        for j in range(n):
            s = voices[(i0 + j) % n]
            if s.status() != self._PLAYING:
                snd = s
                self._rr[name] = (i0 + j + 1) % n
                break
        if snd is None:
            snd = voices[i0]
            self._rr[name] = (i0 + 1) % n
            snd.stop()
        try:
            snd.setVolume(min(1.0, v))
            snd.setPlayRate(max(0.25, pitch * (1.0 + random.uniform(-var, var))))
            snd.play()
        except Exception:
            return None
        return snd

    def duck_music(self, amount=0.35, dur=1.2):
        """Приглушить музыку (фанфары, вылупление)."""
        self.duck = amount
        self._duck_t = dur

    # ── музыка ────────────────────────────────────────────────────────────
    def play_music(self, track, restart=False):
        if not self.enabled:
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
            a = self._sound(music_file(track, lname))
            if a is not None:
                a.setLoop(True)
                a.setVolume(0.0)
            self.layers.append({"name": lname, "audio": a, "vol": 0.0, "target": 0.0})
        # все слои стартуют в одном кадре — иначе разъедутся по долям
        for L in self.layers:
            if L["audio"] is not None:
                L["audio"].play()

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
    def pick_battle_track(history):
        """Случайный боевой трек, кроме двух последних сыгранных."""
        if isinstance(history, int):
            history = [history]
        recent = [h for h in (history or []) if isinstance(h, int)][-2:]
        choices = [i for i in range(len(BATTLE_TRACKS)) if i not in recent]
        return random.choice(choices or list(range(len(BATTLE_TRACKS))))

    def battle_track_name(self):
        if self.track and self.track.startswith("battle"):
            try:
                return BATTLE_TRACKS[int(self.track[6:])]["name"]
            except (ValueError, IndexError):
                return ""
        return ""

    def battle_track_genre(self):
        if self.track and self.track.startswith("battle"):
            try:
                return BATTLE_TRACKS[int(self.track[6:])].get("genre", "")
            except (ValueError, IndexError):
                return ""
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
        try:
            self.mgr.update()
        except Exception:
            pass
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
            a = L["audio"]
            if a is not None:
                v = L["vol"] * mv
                if abs(v - L.get("_sent", -1.0)) > 0.002:
                    L["_sent"] = v
                    a.setVolume(v)
        alive = []
        for L in self.dying:
            L["vol"] -= dt * 1.5
            if L["vol"] <= 0:
                try:
                    L["audio"].stop()
                except Exception:
                    pass
            else:
                try:
                    L["audio"].setVolume(L["vol"] * mv)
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

    def shutdown(self):
        for L in self.layers + self.dying:
            try:
                L["audio"].stop()
            except Exception:
                pass
        self.layers, self.dying = [], []
        for voices in self.pool.values():
            for s in voices:
                try:
                    s.stop()
                except Exception:
                    pass


if __name__ == "__main__":
    t0 = time.time()
    for frac, label in generate_all():
        print(f"{frac * 100:5.1f}%  {label}  ({time.time() - t0:.1f} c)")
    total = sum(os.path.getsize(os.path.join(AUDIO_DIR, f)) for f in os.listdir(AUDIO_DIR))
    print(f"Готово за {time.time() - t0:.1f} с, {total / 1e6:.1f} МБ")
