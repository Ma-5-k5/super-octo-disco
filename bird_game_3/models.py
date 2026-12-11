# -*- coding: utf-8 -*-
"""
BIRD GAME 3 v3.10 — models.py
Процедурная графика из примитивов:
  • шейдер с плоским затенением, солнцем, амбиентом, туманом и свечением
  • меш-примитивы (low-poly сфера, конус, цилиндр, перо, тор, кольцо, звезда…)
    и MeshBuilder — склейка тысяч примитивов в один меш с вершинными цветами
  • BirdModel — птица: крылья на плечах, втягивающиеся лапы, веки, злые брови,
    клюв из двух конусов, хвосты всех типов, Жар-Птица с лентами и частицами
  • EggModel, NestModel, подиум, небо
  • декор карт: дома, ели, деревья, пальмы, месы, грибы, фонари, вагоны, ЛЭП…
  • Effects — частицы, кольца, вспышки, лучи, молнии
  • UI-примитивы (общие для HUD и экранов): шрифт, панели, кнопки, бары, звёзды
  • PreviewRenderer — рендер превью птиц в текстуры для карточек
"""

import math
import os
import random
from pathlib import Path

import numpy as np
from panda3d.core import (NodePath, TransparencyAttrib, Texture as PandaTexture,
                          FrameBufferProperties, PerspectiveLens, ColorBlendAttrib, GeomVertexArrayFormat,
                          GeomVertexFormat, GeomVertexData, GeomTriangles, Geom, GeomNode, InternalName,
                          OmniBoundingVolume, SamplerState, Shader as PandaShader)
from ursina import (Entity, Mesh, Shader, Vec2, Vec3, Vec4, Color, Text, Button, Quad,
                    camera, scene, destroy, application, mouse, held_keys)
import ursina.text as _ursina_text

import data as D

GAME_DIR = os.path.dirname(os.path.abspath(__file__))
UI = D.UI


# ═══════════════════════════════════════════════════════════════════════════
#  ЦВЕТА
# ═══════════════════════════════════════════════════════════════════════════

def rgba(c, a=1.0):
    """hex / (r,g,b) / (r,g,b,a) / Color -> кортеж (r,g,b,a) 0..1."""
    if isinstance(c, str):
        r, g, b = D.hex_to_rgb(c)
        return (r, g, b, a)
    if len(c) == 3:
        return (float(c[0]), float(c[1]), float(c[2]), a)
    return (float(c[0]), float(c[1]), float(c[2]), float(c[3]))


def col(c, a=1.0):
    return Color(*rgba(c, a))


def lerp_rgba(c1, c2, t):
    a, b = rgba(c1), rgba(c2)
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(4))


# ═══════════════════════════════════════════════════════════════════════════
#  ШЕЙДЕР: плоское затенение (нормаль из производных), солнце, туман, свечение
# ═══════════════════════════════════════════════════════════════════════════

_VS = '''#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
in vec4 p3d_Vertex;
in vec4 p3d_Color;
in vec2 p3d_MultiTexCoord0;
out vec3 wpos;
out vec4 vcol;
out vec2 uv;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    wpos = (p3d_ModelMatrix * p3d_Vertex).xyz;
    vcol = p3d_Color;
    uv = p3d_MultiTexCoord0;
}
'''

_FS = '''#version 140
uniform sampler2D p3d_Texture0;
uniform vec4 p3d_ColorScale;
uniform mat4 p3d_ViewMatrixInverse;
uniform vec3 sun_dir;
uniform vec3 sun_col;
uniform vec3 amb_col;
uniform vec4 fog_col;
uniform float fog_density;
uniform float emissive;
uniform float fog_mul;
in vec3 wpos;
in vec4 vcol;
in vec2 uv;
out vec4 fragColor;
void main() {
    vec4 c = texture(p3d_Texture0, uv) * p3d_ColorScale * vcol;
    vec3 n = normalize(cross(dFdx(wpos), dFdy(wpos)));
    vec3 cam = p3d_ViewMatrixInverse[3].xyz;
    vec3 v = normalize(cam - wpos);
    if (dot(n, v) < 0.0) n = -n;
    float diff = max(dot(n, -sun_dir), 0.0);
    float rim = pow(1.0 - max(dot(n, v), 0.0), 3.0) * 0.18;
    vec3 lit = c.rgb * (amb_col + sun_col * diff) + c.rgb * rim;
    vec3 rgb = mix(lit, c.rgb, clamp(emissive, 0.0, 1.0));
    float d = length(cam - wpos);
    float f = 1.0 - exp(-pow(d * fog_density, 2.0));
    rgb = mix(rgb, fog_col.rgb, clamp(f * fog_mul, 0.0, 1.0));
    fragColor = vec4(rgb, c.a);
}
'''

WORLD_SHADER = Shader(name="bg3_world", language=Shader.GLSL, vertex=_VS, fragment=_FS,
                      default_input={"emissive": 0.0, "fog_mul": 1.0})

LIGHT_DEFAULT = {
    "sun_dir": (0.45, -1.0, 0.35), "sun_col": "#fff1dc", "amb_col": "#56607a",
    "fog_col": "#070912", "fog_density": 0.0,
}


def set_lighting(node=None, sun_dir=None, sun_col=None, amb_col=None, fog_col=None, fog_density=None,
                 sun_power=1.0, amb_power=1.0):
    """Глобальное освещение: шейдер-инпуты на корень сцены (наследуются всеми)."""
    node = node if node is not None else scene
    sd = Vec3(*(sun_dir or LIGHT_DEFAULT["sun_dir"])).normalized()
    sc = rgba(sun_col or LIGHT_DEFAULT["sun_col"])
    ac = rgba(amb_col or LIGHT_DEFAULT["amb_col"])
    fc = rgba(fog_col or LIGHT_DEFAULT["fog_col"])
    fd = LIGHT_DEFAULT["fog_density"] if fog_density is None else fog_density
    node.set_shader_input("sun_dir", sd)
    node.set_shader_input("sun_col", Vec3(sc[0] * sun_power, sc[1] * sun_power, sc[2] * sun_power))
    node.set_shader_input("amb_col", Vec3(ac[0] * amb_power, ac[1] * amb_power, ac[2] * amb_power))
    node.set_shader_input("fog_col", Vec4(fc[0], fc[1], fc[2], 1.0))
    node.set_shader_input("fog_density", float(fd))
    try:
        scene.fog_color = col(fc)
        scene.fog_density = float(fd) * 0.0
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════════════════════
#  ПРИМИТИВЫ И MESHBUILDER
# ═══════════════════════════════════════════════════════════════════════════

def rot_mat(rx=0.0, ry=0.0, rz=0.0):
    """Матрица поворота в соглашении Ursina (y-up, left): M = Ry @ Rx @ Rz."""
    ax, ay, az = math.radians(rx), math.radians(ry), math.radians(rz)
    cx, sx = math.cos(ax), math.sin(ax)
    cy, sy = math.cos(ay), math.sin(ay)
    cz, sz = math.cos(az), math.sin(az)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, sz, 0], [-sz, cz, 0], [0, 0, 1]])
    return Ry @ Rx @ Rz


def _prim_sphere(rings=5, segs=8):
    V = [(0.0, 0.5, 0.0)]
    for i in range(1, rings):
        phi = math.pi * i / rings
        y = 0.5 * math.cos(phi)
        r = 0.5 * math.sin(phi)
        off = (math.pi / segs) * (i % 2)
        for j in range(segs):
            th = 2 * math.pi * j / segs + off
            V.append((r * math.sin(th), y, r * math.cos(th)))
    V.append((0.0, -0.5, 0.0))
    T = []
    for j in range(segs):
        T.append((0, 1 + j, 1 + (j + 1) % segs))
    for i in range(rings - 2):
        a0 = 1 + i * segs
        b0 = 1 + (i + 1) * segs
        for j in range(segs):
            a, a2 = a0 + j, a0 + (j + 1) % segs
            b, b2 = b0 + j, b0 + (j + 1) % segs
            T.append((a, b, b2))
            T.append((a, b2, a2))
    last = len(V) - 1
    base = 1 + (rings - 2) * segs
    for j in range(segs):
        T.append((last, base + (j + 1) % segs, base + j))
    return np.array(V, float), np.array(T, int)


def _prim_hemi(rings=3, segs=8):
    """Полусфера купол по +y, основание в y=0."""
    V = [(0.0, 0.5, 0.0)]
    for i in range(1, rings + 1):
        phi = (math.pi / 2) * i / rings
        y = 0.5 * math.cos(phi)
        r = 0.5 * math.sin(phi)
        for j in range(segs):
            th = 2 * math.pi * j / segs
            V.append((r * math.sin(th), y, r * math.cos(th)))
    T = []
    for j in range(segs):
        T.append((0, 1 + j, 1 + (j + 1) % segs))
    for i in range(rings - 1):
        a0 = 1 + i * segs
        b0 = 1 + (i + 1) * segs
        for j in range(segs):
            a, a2 = a0 + j, a0 + (j + 1) % segs
            b, b2 = b0 + j, b0 + (j + 1) % segs
            T.append((a, b, b2))
            T.append((a, b2, a2))
    c = len(V)
    V.append((0.0, 0.0, 0.0))
    b0 = 1 + (rings - 1) * segs
    for j in range(segs):
        T.append((c, b0 + (j + 1) % segs, b0 + j))
    return np.array(V, float), np.array(T, int)


def _prim_cone(segs=6):
    V = [(0.0, 1.0, 0.0), (0.0, 0.0, 0.0)]
    for j in range(segs):
        th = 2 * math.pi * j / segs
        V.append((0.5 * math.sin(th), 0.0, 0.5 * math.cos(th)))
    T = []
    for j in range(segs):
        a, b = 2 + j, 2 + (j + 1) % segs
        T.append((0, a, b))
        T.append((1, b, a))
    return np.array(V, float), np.array(T, int)


def _prim_cyl(segs=6, r_top=0.5):
    V = [(0.0, 0.0, 0.0), (0.0, 1.0, 0.0)]
    for j in range(segs):
        th = 2 * math.pi * j / segs
        V.append((0.5 * math.sin(th), 0.0, 0.5 * math.cos(th)))
        V.append((r_top * math.sin(th), 1.0, r_top * math.cos(th)))
    T = []
    for j in range(segs):
        a, b = 2 + 2 * j, 2 + 2 * ((j + 1) % segs)
        T.append((a, b, b + 1))
        T.append((a, b + 1, a + 1))
        T.append((0, b, a))
        T.append((1, a + 1, b + 1))
    return np.array(V, float), np.array(T, int)


def _prim_box():
    V = [(-.5, -.5, -.5), (.5, -.5, -.5), (.5, .5, -.5), (-.5, .5, -.5),
         (-.5, -.5, .5), (.5, -.5, .5), (.5, .5, .5), (-.5, .5, .5)]
    T = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
         (3, 7, 6), (3, 6, 2), (1, 2, 6), (1, 6, 5), (0, 4, 7), (0, 7, 3)]
    return np.array(V, float), np.array(T, int)


def _prim_feather():
    """Перо: ромб длиной 1 вдоль +z (основание в 0)."""
    V = [(0, 0, 0), (-0.25, 0, 0.35), (0.25, 0, 0.35), (0, 0, 1.0), (0, 0.06, 0.4), (0, -0.06, 0.4)]
    T = [(0, 1, 4), (0, 4, 2), (1, 3, 4), (4, 3, 2), (0, 5, 1), (0, 2, 5), (1, 5, 3), (5, 2, 3)]
    return np.array(V, float), np.array(T, int)


def _prim_wedge():
    """Треугольная призма (крыша): основание 1×1 по xz, конёк по оси z на y=1."""
    V = [(-.5, 0, -.5), (.5, 0, -.5), (0, 1, -.5), (-.5, 0, .5), (.5, 0, .5), (0, 1, .5)]
    T = [(0, 1, 2), (3, 5, 4), (0, 3, 4), (0, 4, 1), (0, 2, 5), (0, 5, 3), (1, 4, 5), (1, 5, 2)]
    return np.array(V, float), np.array(T, int)


def _prim_torus(segs=12, sides=5, R=0.5, r=0.12):
    V = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        for j in range(sides):
            b = 2 * math.pi * j / sides
            x = (R + r * math.cos(b)) * math.cos(a)
            z = (R + r * math.cos(b)) * math.sin(a)
            y = r * math.sin(b)
            V.append((x, y, z))
    T = []
    for i in range(segs):
        for j in range(sides):
            a = i * sides + j
            b = ((i + 1) % segs) * sides + j
            c = ((i + 1) % segs) * sides + (j + 1) % sides
            d = i * sides + (j + 1) % sides
            T.append((a, b, c))
            T.append((a, c, d))
    return np.array(V, float), np.array(T, int)


def _prim_ring(segs=48, inner=0.86, outer=1.0):
    V = []
    for j in range(segs):
        th = 2 * math.pi * j / segs
        V.append((inner * math.sin(th), 0.0, inner * math.cos(th)))
        V.append((outer * math.sin(th), 0.0, outer * math.cos(th)))
    T = []
    for j in range(segs):
        a, b = 2 * j, 2 * ((j + 1) % segs)
        T.append((a, b, b + 1))
        T.append((a, b + 1, a + 1))
    return np.array(V, float), np.array(T, int)


def _prim_disc(segs=24):
    V = [(0.0, 0.0, 0.0)]
    for j in range(segs):
        th = 2 * math.pi * j / segs
        V.append((0.5 * math.sin(th), 0.0, 0.5 * math.cos(th)))
    T = [(0, 1 + j, 1 + (j + 1) % segs) for j in range(segs)]
    return np.array(V, float), np.array(T, int)


def _prim_open_cyl(segs=64):
    V = []
    for j in range(segs):
        th = 2 * math.pi * j / segs
        V.append((math.sin(th), 0.0, math.cos(th)))
        V.append((math.sin(th), 1.0, math.cos(th)))
    T = []
    for j in range(segs):
        a, b = 2 * j, 2 * ((j + 1) % segs)
        T.append((a, b, b + 1))
        T.append((a, b + 1, a + 1))
    return np.array(V, float), np.array(T, int)


def _prim_quad():
    V = [(-.5, -.5, 0), (.5, -.5, 0), (.5, .5, 0), (-.5, .5, 0)]
    return np.array(V, float), np.array([(0, 1, 2), (0, 2, 3)], int)


def _prim_star2d():
    V = [(0.0, 0.0, 0.0)]
    for i in range(10):
        r = 0.5 if i % 2 == 0 else 0.21
        a = math.pi / 2 + i * math.pi / 5
        V.append((r * math.cos(a), r * math.sin(a), 0.0))
    T = [(0, 1 + i, 1 + (i + 1) % 10) for i in range(10)]
    return np.array(V, float), np.array(T, int)


def _prim_egg(rings=9, segs=12):
    V, T = _prim_sphere(rings, segs)
    V = V.copy()
    y = V[:, 1]
    taper = 1.0 - 0.22 * np.clip(y / 0.5, 0, 1)
    V[:, 0] *= taper
    V[:, 2] *= taper
    V[:, 1] *= 1.32
    return V, T


PRIMS = {
    "sphere": _prim_sphere(5, 8),
    "sphere_hi": _prim_sphere(8, 12),
    "hemi": _prim_hemi(3, 8),
    "cone": _prim_cone(6),
    "cone8": _prim_cone(8),
    "cyl": _prim_cyl(6),
    "cyl8": _prim_cyl(8),
    "cyl12": _prim_cyl(12),
    "taper": _prim_cyl(6, 0.32),
    "box": _prim_box(),
    "feather": _prim_feather(),
    "wedge": _prim_wedge(),
    "torus": _prim_torus(),
    "ring": _prim_ring(),
    "ring_thin": _prim_ring(64, 0.93, 1.0),
    "disc": _prim_disc(),
    "open_cyl": _prim_open_cyl(),
    "quad": _prim_quad(),
    "star2d": _prim_star2d(),
    "egg": _prim_egg(),
}


class MeshBuilder:
    """Склеивает примитивы в один меш с вершинными цветами."""

    def __init__(self):
        self.v = []
        self.t = []
        self.c = []
        self.n = 0

    def add(self, prim, pos=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), color="#ffffff", alpha=1.0, mirror=False):
        V, T = PRIMS[prim]
        if np.isscalar(scale):
            scale = (scale, scale, scale)
        v = V * np.asarray(scale, float)
        if rot != (0, 0, 0):
            v = v @ rot_mat(*rot).T
        v = v + np.asarray(pos, float)
        t = T
        if mirror:
            v = v * np.array([-1.0, 1.0, 1.0])
            t = T[:, ::-1]
        self.v.append(v)
        self.t.append(t + self.n)
        c = rgba(color, alpha)
        self.c.append(np.tile(np.asarray(c, float), (len(V), 1)))
        self.n += len(V)
        return self

    def add_raw(self, verts, tris, colors):
        verts = np.asarray(verts, float)
        self.v.append(verts)
        self.t.append(np.asarray(tris, int) + self.n)
        colors = np.asarray(colors, float)
        if colors.ndim == 1:
            colors = np.tile(colors, (len(verts), 1))
        self.c.append(colors)
        self.n += len(verts)
        return self

    def add_segment(self, a, b, thickness, color, prim="box"):
        """Брусок/цилиндр между точками a и b."""
        a = np.asarray(a, float)
        b = np.asarray(b, float)
        d = b - a
        L = float(np.linalg.norm(d))
        if L < 1e-6:
            return self
        mid = (a + b) / 2
        yaw = math.degrees(math.atan2(d[0], d[2]))
        pitch = -math.degrees(math.asin(D.clamp(d[1] / L, -1, 1)))
        if prim == "box":
            return self.add("box", mid, (thickness, thickness, L), (pitch, yaw, 0), color)
        return self.add(prim, a, (thickness, L, thickness), (pitch + 90, yaw, 0), color)

    def empty(self):
        return self.n == 0

    def build(self):
        if self.n == 0:
            return None
        V = np.concatenate(self.v).astype(np.float32)
        T = np.concatenate(self.t).astype(np.int64)
        C = np.concatenate(self.c).astype(np.float32)
        return Mesh(vertices=[tuple(x) for x in V.tolist()],
                    triangles=[tuple(x) for x in T.tolist()],
                    colors=[Color(*x) for x in C.tolist()], static=True)

    def build_chunks(self, max_verts=60000):
        """Разбить на несколько мешей (большие карты)."""
        out = []
        cur = MeshBuilder()
        for v, t, c in zip(self.v, self.t, self.c):
            base = t.min() if len(t) else 0
            if cur.n + len(v) > max_verts and cur.n > 0:
                out.append(cur.build())
                cur = MeshBuilder()
            cur.add_raw(v, t - base, c)
        if cur.n:
            out.append(cur.build())
        return out


_hidden_root = NodePath("bg3_hidden")
_mesh_cache = {}


def shared_mesh(prim, color="#ffffff"):
    """Копия закэшированного меша (геометрия общая) — для частиц и мелочей."""
    key = (prim, color)
    if key not in _mesh_cache:
        _mesh_cache[key] = MeshBuilder().add(prim, color=color).build()
    return _mesh_cache[key].copyTo(_hidden_root)


def E(mesh=None, parent=None, pos=(0, 0, 0), rot=(0, 0, 0), scale=1, color=(1, 1, 1, 1),
      emissive=0.0, alpha=None, fog=True, two_sided=True, **kw):
    """Сущность с мировым шейдером."""
    e = Entity(parent=parent if parent is not None else scene, model=mesh, position=pos,
               rotation=rot, scale=scale, shader=WORLD_SHADER, **kw)
    c = rgba(color)
    if alpha is not None:
        c = (c[0], c[1], c[2], alpha)
    e.color = Color(*c)
    if emissive:
        e.set_shader_input("emissive", float(emissive))
    if not fog:
        e.set_shader_input("fog_mul", 0.0)
    if two_sided:
        e.setTwoSided(True)
    if c[3] < 0.999:
        make_transparent(e)
    return e


def make_transparent(e, depth_write=False):
    e.setTransparency(TransparencyAttrib.MAlpha)
    e.setDepthWrite(depth_write)


def make_additive(e):
    """Аддитивное смешивание — для свечений (не темнит фон)."""
    e.setTransparency(TransparencyAttrib.MAlpha)
    e.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OIncomingAlpha,
                                      ColorBlendAttrib.OOne))
    e.setDepthWrite(False)
    e.setBin("fixed", 10)


# ═══════════════════════════════════════════════════════════════════════════
#  ШРИФТ И ТЕКСТ (кириллица + ★, эмодзи вычищаются)
# ═══════════════════════════════════════════════════════════════════════════

FONT_CANDIDATES = [
    "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/seguisym.ttf", "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/tahoma.ttf", "C:/Windows/Fonts/ARIALUNI.TTF",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Tahoma.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/noto/NotoSans-Regular.ttf",
]
BOLD_SIBLINGS = {
    "segoeui.ttf": "segoeuib.ttf", "arial.ttf": "arialbd.ttf", "tahoma.ttf": "tahomabd.ttf",
    "DejaVuSans.ttf": "DejaVuSans-Bold.ttf", "FreeSans.ttf": "FreeSansBold.ttf",
    "NotoSans-Regular.ttf": "NotoSans-Bold.ttf", "Arial.ttf": "Arial Bold.ttf",
}

FONT = {"path": None, "name": "OpenSans-Regular.ttf", "bold": None, "pil": None}
_glyph_cache = {}

GLYPH_REPLACE = {
    "★": "*", "☆": "·", "⚠": "!", "✚": "+", "✦": "*", "⏩": "»", "−": "-", "✓": "+", "✗": "x",
    "♦": "◊", "→": "»", "←": "«", "►": "»", "▶": "»", "◀": "«", "⚡": "!", "•": "·",
}


def _font_ok(path, chars):
    try:
        from PIL import ImageFont
        f = ImageFont.truetype(path, 28)
        nd = bytes(f.getmask("\uffff"))
        return all(bytes(f.getmask(ch)) != nd for ch in chars)
    except Exception:
        return False


_orig_search = _ursina_text._search_for_file
_search_cache = {}


def _cached_search(name, folders, file_types=None):
    key = (name, tuple(str(f) for f in folders), tuple(file_types) if file_types else None)
    if key not in _search_cache:
        _search_cache[key] = _orig_search(name, folders, file_types)
    return _search_cache[key]


def setup_fonts():
    """Подобрать шрифт с кириллицей (и по возможности ★). Вызывать после Ursina()."""
    _ursina_text._search_for_file = _cached_search
    best = None
    for p in FONT_CANDIDATES:
        if os.path.exists(p) and _font_ok(p, "АБВЖЩЯабвжщяЁё—«»"):
            score = sum(1 for ch in "★⚠✚×" if _font_ok(p, ch))
            if best is None or score > best[1]:
                best = (p, score)
            if score >= 4:
                break
    if best:
        p = best[0]
        folder = Path(os.path.dirname(p))
        application.fonts_folder = folder
        FONT["path"] = p
        FONT["name"] = os.path.basename(p)
        bold = BOLD_SIBLINGS.get(FONT["name"])
        if bold and os.path.exists(os.path.join(str(folder), bold)):
            FONT["bold"] = bold
    else:
        FONT["path"] = str(Path(application.internal_fonts_folder) / "OpenSans-Regular.ttf")
        FONT["name"] = "OpenSans-Regular.ttf"
    Text.default_font = FONT["name"]
    Text.default_resolution = 1080 * Text.size * 2.2
    _glyph_cache.clear()
    return FONT["name"]


def _supported(ch):
    if ch in _glyph_cache:
        return _glyph_cache[ch]
    o = ord(ch)
    if o < 0x250 or 0x400 <= o <= 0x4FF:
        ok = True
    elif o >= 0x1F000 or 0xFE00 <= o <= 0xFE0F or o in (0x200D, 0x20E3):
        ok = False
    else:
        ok = FONT["path"] is not None and _font_ok(FONT["path"], ch)
    _glyph_cache[ch] = ok
    return ok


def T(s):
    """Подготовить строку для шрифта: убрать эмодзи, заменить неподдерживаемые символы."""
    if s is None:
        return ""
    s = str(s).replace("<", "‹").replace(">", "›")
    out = []
    for ch in s:
        if ch in ("\ufe0f", "\u200d", "\ufe0e"):
            continue
        if _supported(ch):
            out.append(ch)
        elif ch in GLYPH_REPLACE:
            r = GLYPH_REPLACE[ch]
            out.append(r if all(_supported(c) for c in r) else "*")
    res = "".join(out)
    while "  " in res:
        res = res.replace("  ", " ")
    return res.strip()


def has_star_glyph():
    return _supported("★")


# ═══════════════════════════════════════════════════════════════════════════
#  UI-ПРИМИТИВЫ (общие для HUD боя и экранов меню)
# ═══════════════════════════════════════════════════════════════════════════

_rquad_cache = {}


def rquad(w, h, radius):
    """Скруглённый прямоугольник. Геометрия кэшируется по пропорциям и радиусу:
    сотни кнопок и панелей при перестройке экрана больше не генерируют меши заново."""
    asp = round(w / max(h, 1e-6), 3)
    rad = round(min(0.5, radius / max(h, 1e-6)), 3) if radius > 0 else 0.0
    key = (asp, rad)
    m = _rquad_cache.get(key)
    if m is None:
        if rad <= 0:
            m = Quad(radius=0, aspect=asp)
        else:
            m = Quad(radius=rad, aspect=asp, segments=6)
        m.reparentTo(_hidden_root)
        _rquad_cache[key] = m
        if len(_rquad_cache) > 4000:
            _rquad_cache.clear()
    return m.copyTo(_hidden_root)


def ui_rect(parent, pos, size, color, alpha=1.0, radius=0.0, z=0.0, **kw):
    w, h = size
    e = Entity(parent=parent if parent is not None else camera.ui, model=rquad(w, h, radius),
               scale=(w, h), position=(pos[0], pos[1], z), color=col(color, alpha), **kw)
    return e


def label(text, parent=None, pos=(0, 0), scale=1.0, color=None, origin=(-0.5, 0.5), z=-0.01,
          bold=False, wordwrap=None, alpha=1.0, **kw):
    t = Text(text=T(text), parent=parent if parent is not None else camera.ui,
             position=(pos[0], pos[1], z), origin=origin, scale=scale,
             color=col(color or UI["text"], alpha), **kw)
    if bold and FONT["bold"]:
        t.font = FONT["bold"]
    if wordwrap:
        t.wordwrap = wordwrap
    return t


def set_text(t, s):
    """Обновить текст, только если исходная строка изменилась (без T() и
    перестройки TextNode каждый кадр)."""
    if getattr(t, "_raw_text", None) == s:
        return
    t._raw_text = s
    s2 = T(s)
    if t.text != s2:
        t.text = s2


def set_color(e, c, a=None):
    """Цвет сущности с кэшем: если не изменился — ничего не делаем.
    c — hex/tuple/Color; a — альфа (переопределяет)."""
    if isinstance(c, str):
        r = rgba(c)
    else:
        r = (c[0], c[1], c[2], c[3] if len(c) > 3 else 1.0)
    if a is not None:
        r = (r[0], r[1], r[2], a)
    key = (round(r[0], 3), round(r[1], 3), round(r[2], 3), round(r[3], 3))
    if getattr(e, "_cc_key", None) == key:
        return
    e._cc_key = key
    e.color = Color(*r)


def text_width(t):
    try:
        return t.width * t.scale_x
    except Exception:
        return 0.1


class Panel(Entity):
    """Полупрозрачная панель с тонкой голубой рамкой и скруглением."""

    def __init__(self, parent=None, pos=(0, 0), size=(0.5, 0.3), color=None, alpha=None,
                 border=None, border_alpha=0.85, radius=0.014, border_w=0.0022, z=0.0, **kw):
        super().__init__(parent=parent if parent is not None else camera.ui, position=(pos[0], pos[1], z), **kw)
        w, h = size
        self.w, self.h = w, h
        a = UI["panel_alpha"] if alpha is None else alpha
        if border is not False:
            bw = border_w
            self.border = Entity(parent=self, model=rquad(w + 2 * bw, h + 2 * bw, radius + bw),
                                 scale=(w + 2 * bw, h + 2 * bw), z=0.002,
                                 color=col(border or UI["border"], border_alpha))
        else:
            self.border = None
        self.bg = Entity(parent=self, model=rquad(w, h, radius), scale=(w, h), z=0.001,
                         color=col(color or UI["panel"], a))

    def set_border(self, c, a=0.9):
        if self.border:
            set_color(self.border, c, a)

    def top_left(self, dx=0.0, dy=0.0):
        return (-self.w / 2 + dx, self.h / 2 - dy)


class Btn(Button):
    """Кнопка в стиле игры: тёмная заливка, рамка, звук клика."""
    click_sound = None
    hover_sound = None

    def __init__(self, text="", parent=None, pos=(0, 0), size=(0.22, 0.06), color=None, text_color=None,
                 on_click=None, radius=0.012, border=None, text_scale=1.0, z=-0.02, bold=False,
                 accent=None, disabled=False, sound="click", **kw):
        w, h = size
        c = col(color or UI["panel_hi"])
        super().__init__(text="", parent=parent if parent is not None else camera.ui,
                         model=rquad(w, h, radius), scale=(w, h), color=c,
                         position=(pos[0], pos[1], z), radius=radius / h,
                         highlight_color=_tint(c, 0.12), pressed_color=_tint(c, -0.12), **kw)
        self.w, self.h = w, h
        self.base_color = c
        self.accent = accent
        self.sound = sound
        self._fn = on_click
        self.on_click = self._clicked
        self.border_e = None
        if border is not False:
            bw = 0.0022
            self.border_e = Entity(parent=self, model=rquad(w + 2 * bw, h + 2 * bw, radius + bw),
                                   scale=((w + 2 * bw) / w, (h + 2 * bw) / h), z=0.01,
                                   color=col(border or (accent or UI["border"]), 0.9))
        self.lbl = Text(text=T(text), parent=self, origin=(0, 0), z=-0.02,
                        color=col(text_color or UI["text"]))
        if bold and FONT["bold"]:
            self.lbl.font = FONT["bold"]
        self.lbl.world_parent = camera.ui if parent is None else self.parent
        self.lbl.position = (pos[0], pos[1], z - 0.02)
        self.lbl.scale = text_scale
        self.lbl.world_parent = self
        self.set_disabled(disabled)

    def _clicked(self):
        if self.disabled:
            return
        if self.sound and Btn.click_sound:
            Btn.click_sound(self.sound)
        if self._fn:
            self._fn()

    def on_mouse_enter(self):
        if not self.disabled and Btn.hover_sound:
            Btn.hover_sound()

    def set_text(self, s):
        set_text(self.lbl, s)

    def set_color(self, c):
        c = col(c)
        self.base_color = c
        self.color = c
        self.highlight_color = _tint(c, 0.12)
        self.pressed_color = _tint(c, -0.12)

    def set_disabled(self, d):
        self.disabled = bool(d)
        if self.disabled:
            dc = _tint(self.base_color, -0.25)
            self.color = dc
            self.highlight_color = dc
            self.pressed_color = dc
            self.lbl.color = col(UI["text_mute"])
        else:
            self.color = self.base_color
            self.highlight_color = _tint(self.base_color, 0.12)
            self.pressed_color = _tint(self.base_color, -0.12)
            self.lbl.color = col(UI["text"])

    def set_border(self, c, a=0.95):
        if self.border_e:
            set_color(self.border_e, c, a)


def _tint(c, k):
    r, g, b, a = rgba(c)
    if k >= 0:
        return Color(r + (1 - r) * k, g + (1 - g) * k, b + (1 - b) * k, a)
    return Color(r * (1 + k), g * (1 + k), b * (1 + k), a)


class Bar(Entity):
    """Полоса прогресса (HP, стамина, опыт)."""

    def __init__(self, parent=None, pos=(0, 0), size=(0.3, 0.02), fg=None, bg="#000000", bg_alpha=0.55,
                 radius=0.006, value=1.0, z=-0.01, border=None, **kw):
        super().__init__(parent=parent if parent is not None else camera.ui, position=(pos[0], pos[1], z), **kw)
        w, h = size
        self.w, self.h = w, h
        if border:
            Entity(parent=self, model=rquad(w + 0.004, h + 0.004, radius + 0.002), scale=(w + 0.004, h + 0.004),
                   z=0.002, color=col(border, 0.8))
        self.bg = Entity(parent=self, model=rquad(w, h, radius), scale=(w, h), color=col(bg, bg_alpha), z=0.001)
        self.ghost = Entity(parent=self, model=Quad(radius=0), origin=(-0.5, 0), x=-w / 2, scale=(w, h * 0.86),
                            color=col("#ffffff", 0.35), z=0.0)
        self.fill = Entity(parent=self, model=Quad(radius=0), origin=(-0.5, 0), x=-w / 2, scale=(w, h * 0.86),
                           color=col(fg or UI["hp"]), z=-0.001)
        self.value = 1.0
        self.ghost_v = 1.0
        self.set(value)

    def set(self, v, color=None):
        v = D.clamp(float(v), 0.0, 1.0)
        self.value = v
        self.fill.scale_x = max(self.w * v, 1e-5)
        self.fill.visible = v > 0.001
        if color is not None:
            self.fill.color = col(color)
        if v > self.ghost_v:
            self.ghost_v = v

    def tick(self, dt):
        """Догоняющая «тень» урона."""
        if self.ghost_v > self.value:
            self.ghost_v = max(self.value, self.ghost_v - dt * 0.6)
        self.ghost.scale_x = max(self.w * self.ghost_v, 1e-5)
        self.ghost.visible = self.ghost_v > self.value + 0.002


class StarRow(Entity):
    """Ряд звёзд (меш-звёзды — не зависят от шрифта)."""

    def __init__(self, parent=None, pos=(0, 0), n=1, total=6, size=0.026, gap=0.004,
                 color_on=None, color_off="#39425a", z=-0.02, origin="left", **kw):
        super().__init__(parent=parent if parent is not None else camera.ui, position=(pos[0], pos[1], z), **kw)
        self.stars = []
        self.size, self.gap, self.total = size, gap, total
        self.color_on = color_on or UI["amber"]
        self.color_off = color_off
        width = total * size + (total - 1) * gap
        x0 = 0.0 if origin == "left" else (-width / 2 if origin == "center" else -width)
        for i in range(total):
            s = Entity(parent=self, model=shared_mesh("star2d"), scale=size,
                       position=(x0 + size / 2 + i * (size + gap), 0, 0))
            self.stars.append(s)
        self.width = width
        self.set(n)

    def set(self, n, color_on=None):
        if color_on:
            self.color_on = color_on
        for i, s in enumerate(self.stars):
            s.color = col(self.color_on if i < n else self.color_off)


class Chip(Entity):
    """Плашка-«пилюля» с текстом."""

    def __init__(self, text, parent=None, pos=(0, 0), color=None, text_color=None, h=0.032,
                 scale=0.78, alpha=0.9, z=-0.01, origin="left", bold=True, **kw):
        super().__init__(parent=parent if parent is not None else camera.ui, position=(pos[0], pos[1], z), **kw)
        self.lbl = label(text, self, (0, 0), scale=scale, color=text_color or UI["bg"], origin=(0, 0), z=-0.002,
                         bold=bold)
        w = text_width(self.lbl) + h * 0.8
        self.w, self.h = w, h
        self.bg = Entity(parent=self, model=rquad(w, h, h / 2), scale=(w, h), color=col(color or UI["cyan"], alpha))
        dx = w / 2 if origin == "left" else (-w / 2 if origin == "right" else 0.0)
        self.bg.x = dx
        self.lbl.x = dx

    def set(self, text, color=None):
        set_text(self.lbl, text)
        if color:
            self.bg.color = col(color, 0.9)


def gradient_mesh(w, h, c1, c2, horizontal=True):
    V = [(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)]
    a, b = rgba(c1), rgba(c2)
    C = [a, b, b, a] if horizontal else [a, a, b, b]
    return Mesh(vertices=V, triangles=[(0, 1, 2), (0, 2, 3)], colors=[Color(*c) for c in C])


class GradientTag(Entity):
    """Тег с градиентом (например, «УНИКАЛЬНАЯ» — фиолетовый)."""

    def __init__(self, text, parent=None, pos=(0, 0), c1=None, c2=None, h=0.032, scale=0.75, z=-0.01, **kw):
        super().__init__(parent=parent if parent is not None else camera.ui, position=(pos[0], pos[1], z), **kw)
        c1 = c1 or UI["unique_grad"][0]
        c2 = c2 or UI["unique_grad"][1]
        self.lbl = label(text, self, (0, 0), scale=scale, color="#ffffff", origin=(0, 0), z=-0.002, bold=True)
        w = text_width(self.lbl) + h
        self.w = w
        self.bg = Entity(parent=self, model=gradient_mesh(w, h, c1, c2), z=0.0)
        self.bg.x = w / 2
        self.lbl.x = w / 2


class UISlider(Entity):
    """Свой слайдер: дорожка, заливка, ручка, подпись и значение."""

    def __init__(self, text, parent=None, pos=(0, 0), width=0.42, value=0.5, vmin=0.0, vmax=1.0,
                 on_change=None, fmt=None, z=-0.02, **kw):
        super().__init__(parent=parent if parent is not None else camera.ui, position=(pos[0], pos[1], z), **kw)
        self.width, self.vmin, self.vmax = width, vmin, vmax
        self.on_change = on_change
        self.fmt = fmt or (lambda v: f"{int(round(v * 100))}%")
        self.title = label(text, self, (0, 0.03), scale=0.9, color=UI["text_dim"])
        self.val_lbl = label("", self, (width, 0.03), scale=0.9, color=UI["cyan"], origin=(0.5, 0.5))
        self.track = Entity(parent=self, model=rquad(width, 0.012, 0.006), scale=(width, 0.012),
                            x=width / 2, color=col("#1e293b"), collider="box")
        self.fill = Entity(parent=self, model=Quad(radius=0), origin=(-0.5, 0), scale=(width, 0.012),
                           color=col(UI["cyan"]), z=-0.001)
        self.knob = Entity(parent=self, model=rquad(0.022, 0.022, 0.011), scale=(0.022, 0.022),
                           color=col("#e6edf7"), z=-0.003)
        self.dragging = False
        self.value = value
        self.set(value, notify=False)

    def set(self, v, notify=True):
        v = D.clamp(v, self.vmin, self.vmax)
        self.value = v
        k = (v - self.vmin) / max(self.vmax - self.vmin, 1e-6)
        self.fill.scale_x = max(self.width * k, 1e-5)
        self.knob.x = self.width * k
        set_text(self.val_lbl, self.fmt(v))
        if notify and self.on_change:
            self.on_change(v)

    def input(self, key):
        if not self.enabled:
            return
        if key == "left mouse down" and (self.track.hovered or self.knob.hovered):
            self.dragging = True
        elif key == "left mouse up":
            self.dragging = False

    def update(self):
        if self.dragging and self.enabled:
            p = self.track.get_position(camera.ui)
            left = p.x - self.width / 2
            k = D.clamp((mouse.x - left) / self.width, 0, 1)
            self.set(self.vmin + k * (self.vmax - self.vmin))


class Segmented(Entity):
    """Сегментированный переключатель (несколько вариантов)."""

    def __init__(self, options, parent=None, pos=(0, 0), width=0.5, h=0.05, value=None, on_change=None,
                 colors=None, z=-0.02, text_scale=0.85, **kw):
        super().__init__(parent=parent if parent is not None else camera.ui, position=(pos[0], pos[1], z), **kw)
        self.options = options
        self.on_change = on_change
        self.buttons = []
        n = len(options)
        gap = 0.006
        bw = (width - gap * (n - 1)) / n
        for i, (key, title) in enumerate(options):
            b = Btn(title, parent=self, pos=(bw / 2 + i * (bw + gap), 0), size=(bw, h), text_scale=text_scale,
                    on_click=lambda k=key: self.set(k), radius=0.01, z=-0.001)
            b.key = key
            if colors and key in colors:
                b.accent_c = colors[key]
            else:
                b.accent_c = UI["cyan"]
            self.buttons.append(b)
        self.value = value if value is not None else options[0][0]
        self.set(self.value, notify=False)

    def set(self, key, notify=True):
        self.value = key
        for b in self.buttons:
            if b.key == key:
                b.set_color(_tint(col(b.accent_c), -0.55))
                b.set_border(b.accent_c)
            else:
                b.set_color(UI["panel_hi"])
                b.set_border(UI["border"], 0.7)
        if notify and self.on_change:
            self.on_change(key)


# ═══════════════════════════════════════════════════════════════════════════
#  МОДЕЛЬ ПТИЦЫ
# ═══════════════════════════════════════════════════════════════════════════

BODY_DIMS = {
    "round":   {"w": 0.80, "h": 0.74, "l": 0.92, "hr": 0.27, "up": 0.40, "fwd": 0.30},
    "slim":    {"w": 0.68, "h": 0.62, "l": 1.05, "hr": 0.24, "up": 0.36, "fwd": 0.40},
    "upright": {"w": 0.80, "h": 0.92, "l": 0.78, "hr": 0.29, "up": 0.58, "fwd": 0.10},
    "long":    {"w": 0.78, "h": 0.60, "l": 1.12, "hr": 0.21, "up": 0.30, "fwd": 0.45},
    "tiny":    {"w": 0.56, "h": 0.52, "l": 0.72, "hr": 0.25, "up": 0.30, "fwd": 0.28},
}

EYE_WHITE = "#f4f4ee"
PUPIL = "#121218"


def _dark(c, k=0.45):
    return D.shade(c, -k)


def _lum(c):
    r, g, b = D.hex_to_rgb(c)
    return 0.3 * r + 0.59 * g + 0.11 * b


# ── профили анимации — в data.py (по ним же считается «контент» птицы) ──
ANIM_DEFAULT = D.ANIM_DEFAULT
ANIM_STYLES = D.ANIM_STYLES


class BirdModel(Entity):
    """
    Low-poly птица из примитивов. Ноги в y=0 (стоит НА поверхности).
    animate(dt, mode, speed, pitch, roll, moving) — режимы: static / sleep / ground / fly / stall / dead.
    """

    def __init__(self, bird_id, skin=0, evolved=False, colors=None, parent=None, particles=True,
                 statue=False, **kw):
        super().__init__(parent=parent if parent is not None else scene, **kw)
        self.bird_id = bird_id
        self.b = D.get_bird(bird_id)
        self.shape = self.b["shape"]
        self.evolved = evolved
        self.statue = statue
        self.cols = dict(colors) if colors else D.bird_colors(bird_id, skin, evolved)
        self.is_phoenix = bird_id == "phoenix"
        self.is_humming = bird_id == "hummingbird"
        self.flies = D.can_fly(bird_id, evolved)
        feats = list(self.shape.get("feat", []))
        if evolved and self.b.get("evo"):
            if "flippers" in feats:
                feats.remove("flippers")
            if "tiny_wings" in feats:
                feats.remove("tiny_wings")
            feats.append("evo_glow")
        self.feats = feats
        self.parts = []
        self.lids = []
        self.legs = []
        self.ribbons = []
        self.embers = []
        self.halo = None
        self.t = random.random() * 10
        self.fk = 0.0
        self.wing_phase = random.random() * 6.28
        self.sweep = 80.0
        self.flap = 18.0
        self.blink_t = random.uniform(1.0, 4.0)
        self.blink_k = 0.0
        self.sleep_k = 0.0
        self.flash_t = 0.0
        self.tint = (1.0, 1.0, 1.0)
        self.fan_k = 1.0
        self.pose = Entity(parent=self)
        self.anim = dict(ANIM_DEFAULT, **ANIM_STYLES.get(bird_id, {}))
        self.fx_sink = None
        self.crest_e = None
        self.neck = []
        self.ember_rate = 0.0
        self._ember_acc = 0.0
        self._trail_acc = 0.0
        self._fk_sent = -1.0
        self._pose_p = 0.0
        self._pose_r = 0.0
        self.step_ph = 0.0
        self._glide_clock = random.uniform(0, 5)
        self._glide_k = 0.0
        self._bound_k = 0.0
        self.jab_t = 0.0
        self.jab_pow = 1.0
        self._look_t = random.uniform(0.5, 2.5)
        self._look_yaw = self._look_yaw_t = 0.0
        self._look_tilt = self._look_tilt_t = 0.0
        self._lid_sent = -1.0
        self._sleep_sent = False
        self._tiny_done = False
        self._build()
        self._finalize_bounds()
        self._pose_base_y = float(self.pose.getY())
        self._wing_mode = "flip" if "flippers" in self.feats else ("tiny" if "tiny_wings" in self.feats else "normal")
        glow = self.cols.get("glow")
        if not statue and (self.is_phoenix or "evo_glow" in self.feats or glow):
            self._build_halo(glow or self.cols["accent"])
        if particles and not statue and (self.is_phoenix or (evolved and self.b.get("evo"))
                                         or "glow" in self.feats):
            n = 16 if self.is_phoenix else 6
            self._embers_init(n)

    # ── сборка ────────────────────────────────────────────────────────────
    def _part(self, mb, parent, pos=(0, 0, 0), rot=(0, 0, 0), emissive=0.0, alpha=None):
        m = mb.build()
        e = E(m, parent=parent, pos=pos, rot=rot, emissive=emissive, alpha=alpha)
        e.base_alpha = 1.0 if alpha is None else alpha
        self.parts.append(e)
        return e

    def _build(self):
        sh = self.shape
        c = self.cols
        dims = dict(BODY_DIMS[sh["body"]])
        w, h, l, hr = dims["w"], dims["h"], dims["l"], dims["hr"]
        legs_h = 0.12 + 0.2 * sh["legs"]
        self.legs_h = legs_h
        C = np.array([0.0, legs_h + h * 0.5 - 0.04, 0.0])
        self.C = C
        body_col = c["body"]
        head_col = c["accent"] if "bare_head" in self.feats else body_col
        self.head_col = head_col

        # ── корпус ────────────────────────────────────────────────────────
        mb = MeshBuilder()
        mb.add("sphere", C, (w, h, l), color=body_col)
        if self.bird_id == "penguin":
            mb.add("sphere", C + (0, -h * 0.04, l * 0.2), (w * 0.84, h * 0.9, l * 0.62), color=c["belly"])
        else:
            mb.add("sphere", C + (0, -h * 0.1, l * 0.17), (w * 0.8, h * 0.74, l * 0.7), color=c["belly"])
        if "neck_sheen" in self.feats:
            mb.add("sphere", C + (0, h * 0.3, l * 0.3), (w * 0.72, h * 0.42, l * 0.36), color=c["accent"])
        if "ruff" in self.feats:
            for i in range(7):
                a = -math.pi / 2 + math.pi * i / 6
                mb.add("sphere", C + (math.sin(a) * w * 0.32, h * 0.38, l * 0.22 + math.cos(a) * 0.08),
                       0.2, color="#efe6d6")
        if "spots" in self.feats:
            rng = random.Random(hash(self.bird_id) & 0xffff)
            for _ in range(8):
                a = rng.uniform(0, math.pi * 2)
                mb.add("sphere", C + (math.sin(a) * w * 0.46, rng.uniform(-0.1, 0.2) * h, math.cos(a) * l * 0.46),
                       0.06, color=D.shade(c["belly"], 0.3))

        # шея (длинная — цепочка из 3 суставов, см. ниже; короткая — в корпусе)
        neck_n = int(sh["neck"])
        self.neck = []
        neck_pts = None
        if neck_n > 0:
            N0 = C + np.array([0.0, h * 0.32, l * 0.3])
            rise = 0.2 * neck_n + 0.12
            fwd = 0.08 * neck_n
            Hn = N0 + np.array([0.0, rise, fwd])
            scurve = self.bird_id in ("flamingo", "swan")
            P1 = N0 + np.array([0.0, rise * 0.55, -0.16 if scurve else fwd * 0.2])
            segs = neck_n * 2 + 2
            nr = 0.17 if sh["body"] != "tiny" else 0.12
            neck_col = c["accent"] if self.bird_id == "vulture" else body_col
            if neck_n >= 2:
                neck_pts = (N0, P1, Hn, nr, neck_col, segs)
                mb.add("sphere", N0, (nr * 2.2, nr * 2.2, nr * 2.2), color=neck_col)
            else:
                for i in range(segs + 1):
                    tt = i / segs
                    p = (1 - tt) ** 2 * N0 + 2 * (1 - tt) * tt * P1 + tt ** 2 * Hn
                    r = nr * (1.0 - 0.25 * tt)
                    mb.add("sphere", p, (r * 2, r * 2.1, r * 2), color=neck_col)
            H = Hn + np.array([0.0, hr * 0.55, hr * 0.25])
        else:
            H = C + np.array([0.0, dims["up"], dims["fwd"]])
            if sh["body"] == "upright":
                H = C + np.array([0.0, h * 0.5 + hr * 0.45, 0.06])
        self.H = H
        self.body_e = self._part(mb, self.pose)
        if neck_pts is not None:
            self._build_neck(*neck_pts)

        # ── голова (отдельная группа: наклон во сне) ───────────────────────
        J = H - np.array([0.0, hr * 0.85, 0.0])
        self.head = Entity(parent=self.pose, position=tuple(J))
        self._head_pos0 = Vec3(*J)
        hb = MeshBuilder()
        Hl = H - J  # координаты относительно шарнира
        hb.add("sphere", Hl, hr * 2, color=head_col)
        disc = "facial_disc" in self.feats
        if disc:
            hb.add("sphere", Hl + (0, -hr * 0.02, hr * 0.52), (hr * 1.85, hr * 1.65, hr * 0.5), color=c["belly"])
        if "cap" in self.feats:
            hb.add("sphere", Hl + (0, hr * 0.32, -hr * 0.04), (hr * 2.06, hr * 1.42, hr * 2.04), color=c["accent"])
        if "cheeks" in self.feats:
            for sx in (1, -1):
                hb.add("sphere", Hl + (sx * hr * 0.72, -hr * 0.06, hr * 0.12), (hr * 0.34, hr * 0.8, hr * 0.95),
                       color="#f3f2ec")
        if "bib" in self.feats:
            hb.add("sphere", Hl + (0, -hr * 0.78, hr * 0.4), (hr * 1.05, hr * 0.95, hr * 0.42), color=c["accent"])
        if "gorget" in self.feats:
            hb.add("sphere", Hl + (0, -hr * 0.42, hr * 0.55), (hr * 1.3, hr * 0.9, hr * 0.72), color=c["accent"])
        if "ear_tufts" in self.feats:
            for sx in (1, -1):
                hb.add("cone", Hl + (sx * hr * 0.55, hr * 0.62, hr * 0.05), (hr * 0.42, hr * 0.7, hr * 0.26),
                       (-18, 0, -sx * 24), color=_dark(body_col, 0.2))
        if "comb" in self.feats:
            for i, (zz, rr) in enumerate(((0.35, 0.32), (0.05, 0.38), (-0.25, 0.32), (-0.5, 0.24))):
                hb.add("sphere", Hl + (0, hr * (0.95 - 0.05 * i), hr * zz), (hr * 0.22, hr * rr * 2, hr * rr * 1.4),
                       color=c["accent"])

        # глаза
        side = not disc
        if side:
            er = hr * 0.31
            eye_off = np.array([hr * 0.6, hr * 0.14, hr * 0.5])
            eye_yaw = 38.0
        else:
            er = hr * 0.36
            eye_off = np.array([hr * 0.37, hr * 0.12, hr * 0.8])
            eye_yaw = 12.0
        if self.is_humming:
            er *= 1.08
        self.er = er
        brow_col = "#4a5060" if _lum(head_col) > 0.75 else D.shade(head_col, -0.6)
        if _lum(head_col) < 0.12:
            brow_col = "#050507"
        for sx in (1, -1):
            E_ = Hl + eye_off * np.array([sx, 1, 1])
            yaw = eye_yaw * sx
            fwd = np.array([math.sin(math.radians(yaw)), 0.0, math.cos(math.radians(yaw))])
            if "eye_ring" in self.feats:
                hb.add("sphere", E_ - fwd * er * 0.1, er * 2.5, color="#f0ece0" if _lum(head_col) < 0.7 else "#9aa4b8")
            hb.add("sphere", E_, er * 2, color=EYE_WHITE)
            if disc or "facial_disc" in self.feats:
                hb.add("sphere", E_ + fwd * er * 0.42, er * 1.35, color=c["accent"])
            hb.add("sphere", E_ + fwd * er * 0.55, er * 1.05, color=PUPIL)
            # одиночная злая бровь: внутренний край ниже
            hb.add("box", E_ + np.array([0, er * 1.08, 0]) + fwd * er * 0.35,
                   (er * 2.1, er * 0.36, er * 0.5), (0, yaw, -18 * sx), color=brow_col)
            if "moustache" in self.feats:
                hb.add("sphere", E_ + np.array([0, -er * 1.7, 0]) + fwd * er * 0.1,
                       (er * 0.6, er * 1.7, er * 0.6), color=c["accent"])
            # веко (купол), шарнир в центре глаза
            pivot = Entity(parent=self.head, position=tuple(E_), rotation=(0, yaw, 0))
            lb = MeshBuilder().add("hemi", (0, 0, 0), er * 2.18, (90, 0, 0), color=head_col)
            lid = self._part(lb, pivot)
            lid.rotation_x = -105
            self.lids.append(lid)

        # клюв: два конуса строго вперёд, нижняя челюсть короче
        bk = sh["beak"]
        bl, bt = bk["len"], bk["thick"]
        B = Hl + np.array([0.0, -hr * (0.2 if disc else 0.12), hr * (0.92 if disc else 0.86)])
        bc = c["beak"]
        hb.add("cone8", B + (0, bt * 0.22, -bt * 0.3), (bt * 2.0, bl + bt * 0.3, bt * 1.5), (90, 0, 0), color=bc)
        hb.add("cone8", B + (0, -bt * 0.42, -bt * 0.3), (bt * 1.7, (bl + bt * 0.3) * 0.78, bt * 1.0), (90, 0, 0),
               color=D.shade(bc, -0.12))
        Lu = bl + bt * 0.3
        y_up = B[1] + bt * 0.22
        if bk["hook"]:
            # крючок — продолжение надклювья: начинается там, где сечение конуса
            # совпадает с его основанием, и загибается вниз чуть дальше кончика
            # (раньше отдельный конус под 150° торчал «лишней пирамидой»)
            rh = 0.34
            z_h = B[2] - bt * 0.3 + Lu * (1.0 - rh)
            a = np.array([B[0], y_up - bt * 0.04, z_h])
            b = np.array([B[0], y_up - bt * 0.62, B[2] + bl + bt * 0.08])
            hb.add_segment(a, b, bt * 2.0 * rh, bc, prim="cone8")
        if "cere" in self.feats:
            hb.add("sphere", B + (0, bt * 0.45, -bt * 0.15), (bt * 2.2, bt * 1.2, bt * 1.4), color="#f3c74a")
        if "knob" in self.feats:
            hb.add("sphere", B + (0, bt * 0.7, -bt * 0.1), (bt * 1.6, bt * 1.5, bt * 1.6), color=c["accent"])
        if "comb" in self.feats or "wattle" in self.feats:
            hb.add("sphere", B + (0, -bt * 2.4, -bt * 0.6), (bt * 1.4, bt * 2.8, bt * 1.2), color=c["accent"])
        if self.bird_id == "flamingo":
            # чёрный загнутый кончик — тоже продолжение клюва, без отдельной пирамиды
            z_f = B[2] - bt * 0.3 + Lu * 0.55
            a = np.array([B[0], y_up - bt * 0.1, z_f])
            b = np.array([B[0], y_up - bt * 1.05, B[2] + bl * 1.02])
            hb.add_segment(a, b, bt * 0.95, "#1c1c1c", prim="cone8")
        if self.bird_id == "seagull":
            # красное пятнышко на подклювье — утоплено в него, а не шар рядом
            hb.add("sphere", B + (0, -bt * 0.5, bl * 0.48), (bt * 0.55, bt * 0.36, bt * 0.62), color=c["accent"])

        # хохолок
        nc = int(sh["crest"])
        crest_e = None
        if nc:
            cb = MeshBuilder()
            crest_col = c["accent"]
            if self.bird_id == "woodpecker":
                crest_col = c["accent"]
            for i in range(nc):
                k = (i - (nc - 1) / 2)
                ln = hr * (1.6 if self.is_phoenix else 1.25) * (1.0 - abs(k) * 0.08)
                if self.bird_id == "peacock":
                    cb.add("box", Hl + (k * hr * 0.12, hr * 0.9, -hr * 0.05), (0.015, hr * 1.1, 0.015),
                           (-10, 0, k * 6), color=D.shade(c["body"], 0.2))
                    cb.add("sphere", Hl + (k * hr * 0.17, hr * 1.45, -hr * 0.1), hr * 0.22, color=c["accent"])
                else:
                    col_i = crest_col if not self.is_phoenix else (c["accent"] if i % 2 else c["belly"])
                    cb.add("feather", Hl + (k * hr * 0.1, hr * 0.7, hr * 0.1), (hr * 0.7, 1.0, ln),
                           (-62 - abs(k) * 6, k * 9, 0), color=col_i)
            crest_e = self._part(cb, self.head, emissive=0.55 if self.is_phoenix else 0.0)
        self.crest_e = crest_e
        self.head_e = self._part(hb, self.head)
        if self.neck:
            # голова едет на конце шеи; мировое положение в позе покоя сохраняется
            self.head.world_parent = self.neck_end
            self._head_pos0 = Vec3(*self.head.getPos())
            self._head_p0 = float(self.head.getP())
        else:
            self._head_p0 = 0.0

        # ── крылья (шарнир на плечах) ───────────────────────────────────────
        self.wings = []
        wl = 0.55 * sh["wing"]
        self.wing_len = wl
        for side_ in (1, -1):
            pivot = Entity(parent=self.pose, position=(side_ * w * 0.4, C[1] + h * 0.18, 0.04))
            wb = MeshBuilder()
            glow_b = None
            m = side_ < 0
            wc = c["wing"]
            if self.is_humming:
                wc = c["body"]
            if "flippers" in self.feats:
                wb.add("sphere", (wl * 0.42, 0, -0.02), (wl * 0.95, 0.07, 0.3), color=wc, mirror=m)
            elif "tiny_wings" in self.feats:
                wb.add("feather", (0.02, 0, 0), (0.18, 0.6, 0.22), (0, 110, 0), color=wc, mirror=m)
            elif self.is_phoenix:
                glow_b = MeshBuilder()
                rows = [(0.36, c["body"]), (0.6, c["wing"]), (0.9, c["accent"])]
                for ri, (ln, rc) in enumerate(rows):
                    for fi in range(3):
                        ang = 92 + fi * 14 + ri * 4
                        x0 = wl * (0.12 + ri * 0.22)
                        wb.add("feather", (x0, 0.02 * (2 - ri), 0.02 - fi * 0.05), (0.5 + 0.1 * ri, 1.0, wl * ln * 1.2),
                               (0, ang, 0), color=rc, mirror=m)
                        if ri == 2:
                            tip = np.array([x0, 0, 0]) + np.array([math.sin(math.radians(ang)), 0,
                                                                    math.cos(math.radians(ang))]) * wl * ln * 1.15
                            glow_b.add("sphere", tip, 0.08, color=c["glow"] or c["accent"], mirror=m)
            elif self.is_humming:
                # непрозрачные, толще, изогнутые
                wb.add("feather", (0.0, 0, 0), (0.7, 2.0, wl * 0.6), (0, 82, 0), color=wc, mirror=m)
                wb.add("feather", (wl * 0.5, 0, -0.04), (0.55, 2.0, wl * 0.7), (0, 112, -8), color=D.shade(wc, -0.12),
                       mirror=m)
            else:
                wb.add("sphere", (wl * 0.3, 0.0, -0.03), (wl * 0.66, 0.1, 0.36), color=wc, mirror=m)
                for fi in range(4):
                    ang = 88 + fi * 11
                    wb.add("feather", (wl * 0.42, -0.005, -0.02 - fi * 0.03), (0.42, 1.2, wl * 0.72),
                           (0, ang, 0), color=D.shade(wc, -0.18 + fi * 0.03), mirror=m)
                for fi in range(3):
                    wb.add("feather", (wl * (0.12 + fi * 0.14), -0.01, -0.06), (0.5, 1.0, 0.32),
                           (0, 175 - fi * 8, 0), color=D.shade(wc, -0.08), mirror=m)
                if "spots" in self.feats:
                    for si in range(4):
                        wb.add("sphere", (wl * (0.15 + si * 0.15), 0.045, -0.05 + (si % 2) * 0.05), 0.045,
                               color="#f5f1e6", mirror=m)
            we = self._part(wb, pivot)
            if glow_b is not None:
                self._part(glow_b, pivot, emissive=1.0)
            self.wings.append((pivot, side_))

        # ── лапы (втягиваются в полёте) ──────────────────────────────────────
        leg_col = D.shade(c["beak"], -0.15)
        if self.bird_id == "flamingo":
            leg_col = c["belly"]
        if self.bird_id in ("owl", "sych"):
            leg_col = c["belly"]
        if self.bird_id == "pigeon":
            leg_col = "#c9545e"
        if self.evolved and self.bird_id == "rooster":
            leg_col = "#ffd700"
        leg_r = 0.05 if self.bird_id not in ("owl", "sych", "penguin") else 0.1
        for sx in (1, -1):
            pivot = Entity(parent=self.pose, position=(sx * w * 0.18, legs_h + 0.03, 0.02))
            lb = MeshBuilder()
            lb.add("cyl", (0, -legs_h - 0.03, 0), (leg_r, legs_h + 0.05, leg_r), color=leg_col)
            if self.bird_id == "rooster":
                lb.add("cone", (0, -legs_h * 0.6, -0.02), (0.04, 0.12, 0.04), (-120, 0, 0), color="#e9e2d0" if not self.evolved else "#ffd700")
            leg_e = self._part(lb, pivot)
            toes = Entity(parent=pivot, position=(0, -legs_h - 0.02, 0))
            tb = MeshBuilder()
            tl = 0.16 * (1.2 if self.bird_id in ("owl", "eagle", "vulture") else 1.0)
            for ang in (-32, 0, 32):
                tb.add("cone", (0, 0.015, 0), (0.05, tl, 0.035), (90, ang, 0), color=leg_col)
            tb.add("cone", (0, 0.015, 0), (0.04, tl * 0.6, 0.03), (90, 180, 0), color=leg_col)
            self._part(tb, toes)
            self.legs.append((pivot, toes))

        # ── хвост ──────────────────────────────────────────────────────────
        self.tail = Entity(parent=self.pose, position=(0, C[1] + h * 0.05, -l * 0.44))
        tt = sh["tail"]
        tb = MeshBuilder()
        tcol = c["wing"]
        if tt == "short":
            tb.add("sphere", (0, 0, -0.16), (0.38, 0.1, 0.42), (-12, 0, 0), color=tcol)
        elif tt == "stub":
            tb.add("sphere", (0, -0.05, -0.04), (0.22, 0.12, 0.16), color=tcol)
        elif tt == "tuft":
            tb.add("sphere", (0, -0.02, -0.02), 0.14, color=tcol)
        elif tt == "wedge":
            tb.add("feather", (0, 0, 0), (1.5, 1.0, 0.55), (-12, 180, 0), color=tcol)
            tb.add("feather", (0, 0.01, 0), (1.0, 1.0, 0.5), (-14, 180, 0), color=D.shade(tcol, -0.15))
        elif tt == "fan":
            for i in range(5):
                tb.add("feather", (0, 0, 0), (0.7, 1.0, 0.6), (-10, 180 + (i - 2) * 14, 0),
                       color=D.shade(tcol, -0.05 * abs(i - 2)))
        elif tt == "fork":
            for sx in (1, -1):
                tb.add("feather", (0, 0, 0), (0.45, 1.0, 0.55), (-8, 180 + sx * 16, 0), color=tcol)
        elif tt == "long":
            tb.add("feather", (0, 0, 0), (0.55, 1.0, 0.85), (-6, 180, 0), color=tcol)
            tb.add("feather", (0, 0.01, 0), (0.35, 1.0, 0.7), (-7, 180, 0), color=D.shade(tcol, -0.2))
        elif tt == "arc5":
            tail_cols = ["#1e6b4a", "#174f3a", "#2a7d5a", "#1e6b4a", "#123d2c"]
            if self.evolved:
                tail_cols = ["#1e6b4a", "#d4a017", "#2a7d5a", "#d4a017", "#123d2c"]
            for i in range(5):
                R = 0.42 + i * 0.07
                prev = None
                spread = (i - 2) * 0.06
                for k in range(7):
                    a = math.radians(10 + k * 27)
                    p = np.array([spread, math.sin(a) * R * 1.1, -0.05 - (1 - math.cos(a)) * R * 0.7 - k * 0.02])
                    if prev is not None:
                        tb.add_segment(prev, p, 0.07 - k * 0.006, tail_cols[i])
                    prev = p
            tb.add("feather", (0, 0, 0), (1.0, 1.0, 0.35), (-20, 180, 0), color=tcol)
        elif tt == "peacock":
            nf = 13
            for i in range(nf):
                a = math.radians(-78 + 156 * i / (nf - 1))
                dirv = np.array([math.sin(a) * 0.9, math.cos(a) * 1.0 + 0.15, -0.35])
                dirv = dirv / np.linalg.norm(dirv)
                ln = 1.55
                tip = dirv * ln
                tb.add_segment((0, 0, 0), tip * 0.97, 0.025, "#7a6a3a")
                yaw = math.degrees(math.atan2(dirv[0], dirv[2]))
                pit = -math.degrees(math.asin(D.clamp(dirv[1], -1, 1)))
                tb.add("feather", tip * 0.25, (0.55, 0.5, ln * 0.62), (pit, yaw, 0), color="#0b6b4f")
                # «глаз» на конце пера (смотрит вперёд)
                tb.add("sphere", tip, (0.3, 0.3, 0.06), color="#d4b13a")
                tb.add("sphere", tip + (0, 0, 0.02), (0.22, 0.22, 0.06), color="#0f8a6a")
                tb.add("sphere", tip + (0, 0, 0.035), (0.13, 0.15, 0.06), color="#1e3a8a")
        elif tt == "ribbons9":
            pass
        if not tb.empty():
            self._part(tb, self.tail)
        if tt == "ribbons9":
            self._build_ribbons()
        self.tail_type = tt

    def _build_ribbons(self):
        c = self.cols
        palette = [c["body"], c["wing"], c["belly"], c["accent"]]
        for i in range(9):
            k = i - 4
            root = Entity(parent=self.tail, rotation=(-18 + abs(k) * 3, 180 + k * 9, 0))
            chain = []
            parent = root
            seg_len = 0.36 - abs(k) * 0.012
            for j in range(4):
                sb = MeshBuilder()
                cc = palette[min(j, 3)]
                sb.add("feather", (0, 0, 0), (0.42 - j * 0.05, 0.6, seg_len * 1.25), color=cc)
                em = 0.6 if j == 3 else 0.15 * j
                seg = self._part(sb, parent, emissive=em)
                nxt = Entity(parent=seg, z=seg_len)
                chain.append((seg, nxt))
                parent = nxt
            self.ribbons.append((root, chain, k))
        # ленты в Entity-цепочке: сегмент j — потомок предыдущего узла
        # (чтобы шли «гуськом», перевешиваем сегменты на узлы)
        for root, chain, k in self.ribbons:
            prev_node = root
            for seg, nxt in chain:
                seg.parent = prev_node
                seg.position = (0, 0, 0)
                prev_node = nxt

    def _build_neck(self, N0, P1, Hn, nr, neck_col, segs):
        """Длинная шея: 3 сустава по кривой Безье. Каждый — Entity с куском шеи
        вдоль своей оси +y; следующий сустав — на конце предыдущего."""
        K = 3
        ts = [i / K for i in range(K + 1)]
        pts = [(1 - t) ** 2 * N0 + 2 * (1 - t) * t * P1 + t ** 2 * Hn for t in ts]
        parent = self.pose
        prev_abs = 0.0
        per = max(2, (segs + 1) // K + 1)
        for i in range(K):
            a, b = pts[i], pts[i + 1]
            d = b - a
            L = float(math.hypot(d[1], d[2]))
            ang = math.degrees(math.atan2(d[2], d[1]))   # наклон вперёд от вертикали
            j = Entity(parent=parent, position=tuple(a) if i == 0 else (0, self.neck[-1][2], 0),
                       rotation=(ang - prev_abs, 0, 0))
            sb = MeshBuilder()
            for k in range(per + 1):
                tt = k / per
                gt = (i + tt) / K
                r = nr * (1.0 - 0.25 * gt)
                sb.add("sphere", (0, L * tt, 0), (r * 2, r * 2.1, r * 2), color=neck_col)
            self._part(sb, j)
            self.neck.append([j, ang - prev_abs, L, 0.0])    # узел, угол покоя, длина, текущий сдвиг
            prev_abs = ang
            parent = j
        self.neck_end = Entity(parent=parent, position=(0, self.neck[-1][2], 0))

    def _finalize_bounds(self):
        try:
            mn, mx = self.pose.getTightBounds(self)
            self.bmin = Vec3(mn[0], mn[1], mn[2])
            self.bmax = Vec3(mx[0], mx[1], mx[2])
        except Exception:
            self.bmin = Vec3(-0.6, 0, -0.8)
            self.bmax = Vec3(0.6, 1.4, 0.8)
        if self.bmin.y < -0.001 or self.bmin.y > 0.05:
            self.pose.y -= self.bmin.y
            self.bmax = Vec3(self.bmax.x, self.bmax.y - self.bmin.y, self.bmax.z)
            self.bmin = Vec3(self.bmin.x, 0.0, self.bmin.z)
        self.height = float(self.bmax.y - self.bmin.y)
        self.radius = float(max(abs(self.bmin.x), abs(self.bmax.x), abs(self.bmin.z), abs(self.bmax.z)))
        self.center_y = self.height * 0.5

    def _build_halo(self, glow_col):
        hb = MeshBuilder().add("sphere_hi", (0, 0, 0), 1.0, color=glow_col)
        self.halo = E(hb.build(), parent=self.pose, pos=tuple(self.C + np.array([0, 0.05, 0])),
                      scale=(1.35, 1.25, 1.55), emissive=1.0, alpha=0.13)
        make_additive(self.halo)
        self.halo.base_alpha = 0.13
        self.halo_m = self.halo.model
        self.halo_col = rgba(glow_col)

    def _embers_init(self, n):
        """Искры вокруг огненных/эволюционных птиц — теперь не свои сущности,
        а частицы в общем ParticleBatch (fx_sink задаёт владелец модели)."""
        cols = self.cols.get("particles") or [self.cols.get("glow") or self.cols["accent"], self.cols["accent"]]
        self.ember_cols = [rgba(cc) for cc in cols]
        self.ember_rate = n / 1.1
        self.embers = [True]

    def on_destroy(self):
        self.embers = []
        self.fx_sink = None

    # ── тонировка / вспышки ───────────────────────────────────────────────
    def set_tint(self, r, g=None, b=None):
        if g is None:
            g = b = r
        self.tint = (r, g, b)
        self._apply_tint()

    def _apply_tint(self):
        r, g, b = self.tint
        f = 1.0 + 1.6 * max(0.0, self.flash_t) / 0.1
        key = (round(r * f, 3), round(g * f, 3), round(b * f, 3))
        if key == getattr(self, "_tint_sent", None):
            return
        self._tint_sent = key
        for p in self.parts:
            m = p.model
            if m is not None:
                m.setColorScale(key[0], key[1], key[2], getattr(p, "base_alpha", 1.0))
        if self.halo is not None:
            hc = self.halo_col
            k = min(r, g, b)
            self.halo_m.setColorScale(hc[0], hc[1], hc[2], self.halo.base_alpha * k)

    def flash(self, dur=0.1):
        self.flash_t = dur
        self._apply_tint()

    def set_visible(self, v):
        self.visible = v

    def jab(self, power=1.0):
        """Выпад головой/шеей при клевке."""
        self.jab_t = 0.26
        self.jab_pow = power

    # ── анимация ──────────────────────────────────────────────────────────
    # Все повороты пишутся напрямую в NodePath (без property-сеттеров Ursina):
    #   rotation_x=a → setP(-a); rotation_y=a → setH(-a); rotation_z=a → setR(a)
    def animate(self, dt, mode="static", speed=0.0, pitch=0.0, roll=0.0, moving=False):
        if self.statue:
            return
        self.t += dt
        t = self.t
        P = self.anim
        flying = mode in ("fly", "stall")
        self.fk += ((1.0 if flying else 0.0) - self.fk) * min(1.0, dt * 7.0)
        fk = self.fk
        sx = getattr(self, "_glide_k", 0.0)

        # лапы втягиваются в туловище
        if abs(fk - self._fk_sent) > 0.004:
            self._fk_sent = fk
            for pivot, toes in self.legs:
                pivot.setSy(1.0 - 0.86 * fk)
                toes.setP(80 * fk)
                toes.setScale(1.0 - 0.45 * fk)

        # ── походка / корпус ─────────────────────────────────────────────
        walk = P["walk"]
        bob = 0.0
        head_dz = 0.0
        tp, tr = 0.0, 0.0
        if mode == "fly":
            tp = D.clamp(-pitch * 0.65, -40, 40)
            tr = D.clamp(roll, -35, 35)
            bob = math.sin(self.wing_phase) * (0.06 if P.get("elegant") else 0.03)
        elif mode == "stall":
            tp = 30 + math.sin(t * 9) * 6
            tr = math.sin(t * 7) * 12
        elif mode == "dead":
            tp, tr = 0.0, 80.0
        elif mode == "ground" and moving:
            hz = {"hop": 7.0, "bob": 5.5, "waddle": 4.2, "strut": 4.6, "stilt": 2.6, "scurry": 13.0,
                  "sidestep": 5.0}.get(walk, 5.0) * (0.7 + 0.5 * min(1.5, speed))
            self.step_ph += dt * hz * math.tau
            sp = self.step_ph
            if walk == "hop":
                bob = abs(math.sin(sp * 0.5)) * 0.14
                tp = -6 * abs(math.sin(sp * 0.5))
            elif walk == "bob":
                bob = abs(math.sin(sp)) * 0.035
                head_dz = 0.09 * (math.sin(sp) if math.sin(sp) > -0.2 else -0.2)
            elif walk == "waddle":
                bob = abs(math.sin(sp)) * 0.04
                tr = math.sin(sp) * 10
            elif walk == "strut":
                bob = abs(math.sin(sp)) * 0.045
                tp = -3 + math.sin(sp * 2) * 2
                head_dz = 0.05 * math.sin(sp)
            elif walk == "stilt":
                bob = abs(math.sin(sp)) * 0.03
                head_dz = 0.04 * math.sin(sp)
            elif walk == "scurry":
                bob = abs(math.sin(sp)) * 0.025
                tp = 9
            else:  # sidestep
                bob = abs(math.sin(sp)) * 0.03
                tr = math.sin(sp) * 6
        else:
            # дыхание в покое
            bob = math.sin(t * 2.1) * 0.008
        k = min(1.0, dt * 8)
        self._pose_p += (tp - self._pose_p) * k
        self._pose_r += (tr - self._pose_r) * k
        self.pose.setHpr(0, -self._pose_p, self._pose_r)
        self.pose.setY(self._pose_base_y + bob)

        # ── крылья ───────────────────────────────────────────────────────
        if flying:
            climb = D.clamp(pitch / 40.0, -1.0, 1.0)
            diving = climb < -0.35
            if mode == "stall":
                sweep_t, amp, freq, bias = 6.0, 55.0, 8.5, 0.0
            elif diving:
                fold = (-climb - 0.35) / 0.65
                if P.get("dart"):
                    fold = min(1.0, fold * 1.6)
                sweep_t = 30 + 35 * fold
                amp = 14 - 8 * fold
                freq = 3.5
                bias = 18 * fold
            else:
                sweep_t = 14 - 12 * max(0.0, climb)
                amp = (34 + 20 * max(0.0, climb) + 10 * speed) * P["a"]
                freq = (2.2 + 5.0 * speed + 2.0 * max(0.0, climb)) * P["f"]
                bias = 4.0
            # планирование: окна парения по профилю; при наборе высоты — машем
            g = P.get("glide", 0.0)
            want_glide = 0.0
            if g > 0 and mode == "fly" and not diving and climb < 0.2:
                self._glide_clock += dt
                cyc = 3.2 + 1.6 * g
                if (self._glide_clock % cyc) / cyc < g:
                    want_glide = 1.0
            self._glide_k += (want_glide - self._glide_k) * min(1.0, dt * 2.5)
            gk = self._glide_k
            if P.get("hover") or self.is_humming:
                freq, amp, sweep_t = 16.0, 48.0, 8.0 + math.sin(self.wing_phase * 0.5) * 6
                gk = 0.0
            elif P.get("flutter"):
                amp *= 1.15
                freq *= 1.1
            # «ныряющий» полёт мелких: пачка взмахов — крылья прижаты
            bound_fold = 0.0
            if P.get("bound") and mode == "fly" and not diving:
                ph = (t * 1.7) % 1.0
                bound_fold = 1.0 if ph > 0.62 else 0.0
            self._bound_k += (bound_fold - self._bound_k) * min(1.0, dt * 14)
            self.wing_phase += dt * freq * math.tau * (1.0 - 0.85 * gk) * (1.0 - self._bound_k)
            ph = self.wing_phase
            if P.get("elegant"):
                wave = math.sin(ph) + 0.22 * math.sin(2 * ph)       # медленный подъём, мощный мах
            else:
                wave = math.sin(ph)
            flap_t = bias + amp * wave
            # парение: крылья раскинуты (у хищников — лёгкой «галочкой»)
            glide_flap = (-9.0 if P.get("soar") else -2.0) + math.sin(t * 1.3) * 2.0
            glide_sweep = 24.0 if P.get("gull") else 10.0
            flap_t = flap_t * (1 - gk) + glide_flap * gk
            sweep_t = sweep_t * (1 - gk) + glide_sweep * gk
            # прижатые крылья в «нырке»
            flap_t = flap_t * (1 - self._bound_k) + 22.0 * self._bound_k
            sweep_t = sweep_t * (1 - self._bound_k) + 72.0 * self._bound_k
            self.sweep += (sweep_t - self.sweep) * min(1.0, dt * 6)
            self.flap = flap_t
        else:
            self._glide_k = 0.0
            if self.is_phoenix and mode in ("static", "ground"):
                open_k = (math.sin(t * 0.7) + 1) * 0.5
                open_k = open_k * open_k * (3 - 2 * open_k)
                sweep_t = 80 - 66 * open_k
                flap_t = 20 - 36 * open_k + 3 * math.sin(t * 1.9)
            elif mode == "ground" and moving and P.get("flutter"):
                sweep_t = 40.0
                flap_t = 10 + 22 * math.sin(t * 18)
            else:
                sweep_t = 80.0
                flap_t = 20.0 + (math.sin(t * 1.6) * 1.5 if mode != "sleep" else 0.0)
            kk = min(1.0, dt * 4)
            self.sweep += (sweep_t - self.sweep) * kk
            self.flap += (flap_t - self.flap) * kk
        if self._wing_mode == "flip":
            for pivot, s_ in self.wings:
                pivot.setHpr(-s_ * 8, 0, s_ * (62 + 6 * math.sin(t * 2.0 + s_)))
        elif self._wing_mode == "tiny":
            if not self._tiny_done:
                self._tiny_done = True
                for pivot, s_ in self.wings:
                    pivot.setHpr(-s_ * 70, 0, s_ * 25)
        else:
            sw, fl = self.sweep, self.flap
            for pivot, s_ in self.wings:
                pivot.setHpr(-s_ * sw, 0, s_ * fl)

        # ── хвост ──────────────────────────────────────────────────────
        if self.tail_type == "peacock":
            fan_t = 0.25 if flying else 1.0
            self.fan_k += (fan_t - self.fan_k) * min(1.0, dt * 3)
            self.tail.setSx(max(1e-3, self.fan_k))
            self.tail.setP(-(-40 * (1 - self.fan_k) + math.sin(t * 1.3) * 1.5))
        else:
            ta = math.sin(t * 1.7 * P.get("tail_f", 1.0)) * 3 * P.get("tail_a", 1.0)
            if walk == "hop" and mode == "ground" and moving:
                ta += 10 * abs(math.sin(self.step_ph * 0.5))
            self.tail.setP(-(ta + (D.clamp(pitch, -30, 30) * 0.3 if flying else 0)))
        if self.ribbons:
            fl_ = 8 if flying else 0
            for root, chain, kr in self.ribbons:
                for j, (seg, nxt) in enumerate(chain):
                    amp = 5 + j * 5 + fl_
                    rx = (8 if not flying else -4) + math.sin(t * 1.5 + kr * 0.45 + j * 0.8) * amp
                    ry = math.sin(t * 1.05 + kr * 0.7 + j * 0.5) * (3 + j * 3)
                    seg.setHpr(-ry, -rx, 0)

        # ── веки: моргание и сон ─────────────────────────────────────────
        if mode == "sleep":
            self.sleep_k = min(1.0, self.sleep_k + dt * 2)
        else:
            self.sleep_k = max(0.0, self.sleep_k - dt * 3)
        self.blink_t -= dt
        if self.blink_t <= 0:
            self.blink_k = 0.14
            self.blink_t = random.uniform(2.2, 5.5)
        bl = 0.0
        if self.blink_k > 0:
            self.blink_k -= dt
            bl = math.sin(max(0.0, self.blink_k) / 0.14 * math.pi)
        if mode == "dead":
            bl = 1.0
        closed = max(bl, self.sleep_k)
        if abs(closed - self._lid_sent) > 0.01:
            self._lid_sent = closed
            for lid in self.lids:
                lid.setP(105 - 105 * closed)

        # ── голова и шея ─────────────────────────────────────────────────
        if self.jab_t > 0:
            self.jab_t -= dt
            jk = math.sin(max(0.0, self.jab_t) / 0.26 * math.pi) * self.jab_pow
        else:
            jk = 0.0
        # оглядывание в покое (совы/сычи вертят головой сильнее)
        if not flying and mode != "dead":
            self._look_t -= dt * P.get("look", 1.0)
            if self._look_t <= 0:
                self._look_t = random.uniform(1.6, 4.0)
                wide = 75 if P.get("swivel") else 28
                self._look_yaw_t = random.uniform(-wide, wide) if random.random() < 0.7 else 0.0
                self._look_tilt_t = random.uniform(-14, 14) if random.random() < 0.35 else 0.0
        else:
            self._look_yaw_t = 0.0
            self._look_tilt_t = 0.0
        lk = min(1.0, dt * (9.0 if P.get("swivel") else 5.0))
        self._look_yaw += (self._look_yaw_t - self._look_yaw) * lk
        self._look_tilt += (self._look_tilt_t - self._look_tilt) * lk
        tap = 0.0
        if P.get("tap") and mode in ("static", "ground") and not moving:
            ph = (t * 0.45) % 1.0
            if ph > 0.8:
                tap = abs(math.sin((ph - 0.8) / 0.2 * math.pi * 3)) * 18
        if self.neck:
            if mode == "fly":
                el = math.sin(t * 1.2) * 4 if P.get("elegant") else 0.0
                tgt = (62 + el, 10 - el, -8)
            elif mode == "stall":
                tgt = (25, 8, -6)
            elif mode == "dead":
                tgt = (70, 30, 20)
            elif mode == "ground" and moving:
                sp = self.step_ph
                tgt = (14 + 6 * math.sin(sp), -6 + 8 * math.sin(sp + 0.6), -6)
            else:
                sw_ = math.sin(t * 0.8)
                tgt = (-6 + 3 * sw_, 12 + 4 * math.sin(t * 0.8 + 1.0), -8 + 3 * math.sin(t * 0.8 + 2.0))
            tgt = (tgt[0] + 24 * jk, tgt[1] + 16 * jk, tgt[2] + 4 * jk)
            nk = min(1.0, dt * (12.0 if jk > 0 else 5.0))
            total = 0.0
            for i, seg in enumerate(self.neck):
                seg[3] += (tgt[i] - seg[3]) * nk
                total += seg[3]
                seg[0].setP(-(seg[1] + seg[3]))
            hp = self._head_p0 + total * 0.85 - 14 * self.sleep_k - tap
            self.head.setHpr(-self._look_yaw, hp, self._look_tilt)
        else:
            hp0 = self._head_pos0
            self.head.setPos(hp0[0], hp0[1], hp0[2] + head_dz + 0.12 * jk)
            self.head.setHpr(-self._look_yaw, -(14 * self.sleep_k + 22 * jk + tap), self._look_tilt)
        if not self.is_humming:
            if self.sleep_k > 0.001 or self._sleep_sent:
                self._sleep_sent = self.sleep_k > 0.001
                self.pose.setSy(1.0 - 0.03 * self.sleep_k)
        # хохолок какаду: то поднимается, то опускается
        if self.crest_e is not None and P.get("crest"):
            ck = max(0.0, math.sin(t * 0.9)) ** 2
            if jk > 0:
                ck = 1.0
            self.crest_e.setP(28 * ck)

        # ── свечение, искры, шлейф ───────────────────────────────────────
        if self.halo is not None:
            pulse = 0.75 + 0.25 * math.sin(t * 2.4)
            hc = self.halo_col
            m = min(self.tint)
            self.halo_m.setColorScale(hc[0], hc[1], hc[2], self.halo.base_alpha * pulse * m)
        if self.flash_t > 0:
            self.flash_t -= dt
            self._apply_tint()
        sink = self.fx_sink
        if sink is not None and not self.isHidden():
            if self.embers:
                self._embers_update(dt, flying, sink)
            if flying and P.get("trail"):
                self._trail_update(dt, P["trail"], speed, pitch, sink)

    def _emit_base(self):
        wp = self.getPos(render_root())
        sc = self.getSx(render_root())
        return wp, sc

    def _embers_update(self, dt, flying, sink):
        self._ember_acc += dt * self.ember_rate * (1.6 if flying else 1.0) * max(0.2, sink.q)
        if self._ember_acc < 1.0:
            return
        wp, sc = self._emit_base()
        while self._ember_acc >= 1.0:
            self._ember_acc -= 1.0
            ox = random.uniform(-0.7, 0.7)
            oz = random.uniform(-1.4, 0.4)
            p = (wp[0] + ox * sc, wp[1] + random.uniform(0.3, 1.3) * sc, wp[2] + oz * sc)
            v = (random.uniform(-0.3, 0.3) * sc, random.uniform(0.6, 1.4) * sc, random.uniform(-0.3, 0.3) * sc)
            c = random.choice(self.ember_cols)
            sink.batch.add("box", p, random.uniform(0.7, 1.5), v, 0.0, 0.0, 0.08 * sc, 0.03 * sc, c,
                           0.95 * min(self.tint), 220)

    TRAILS = {
        # частиц/с, цвета (None — палитра птицы), размер, жизнь, ячейка атласа
        "fire": (26, None, 0.2, 0.8, "box"),
        "sparkle": (8, ["#ffffff", "#e0f2fe", "#bae6fd"], 0.16, 0.8, "star2d"),
        "shimmer": (8, ["#22d3ee", "#34d399", "#fbbf24", "#3b82f6"], 0.15, 0.7, "star2d"),
        "spark": (10, None, 0.09, 0.45, "star2d"),
        "wind": (7, ["#e2e8f0", "#cbd5e1"], 0.07, 0.3, "box"),
        "crow": (1.2, ["#111827", "#1f2937"], 0.32, 1.6, "feather"),
        "dust": (2.5, ["#57534e", "#78716c"], 0.16, 1.0, "sphere"),
    }

    def _trail_update(self, dt, kind, speed, pitch, sink):
        rate, cols, size, life, mesh = self.TRAILS[kind]
        if kind == "wind" and speed < 0.9 and pitch > -20:
            return
        self._trail_acc += dt * rate * max(0.25, sink.q)
        if self._trail_acc < 1.0:
            return
        wp, sc = self._emit_base()
        q = self.getQuat(render_root())
        fwd = q.getForward()
        right = q.getRight()
        cols = cols or [self.cols.get("glow") or self.cols["accent"], self.cols["accent"], self.cols["belly"]]
        if kind == "fire" and self.cols.get("particles"):
            cols = self.cols["particles"]
        wl = self.wing_len * sc
        while self._trail_acc >= 1.0:
            self._trail_acc -= 1.0
            r = random.random()
            if kind in ("fire", "sparkle", "shimmer") and r < 0.5:
                side = 1 if r < 0.25 else -1          # с кончиков крыльев
                base = (wp[0] + right[0] * side * wl * 1.1 - fwd[0] * 0.2 * sc,
                        wp[1] + 0.75 * sc,
                        wp[2] + right[2] * side * wl * 1.1 - fwd[2] * 0.2 * sc)
            else:                                     # из-за хвоста
                base = (wp[0] - fwd[0] * 0.9 * sc, wp[1] + 0.6 * sc - fwd[1] * 0.9 * sc,
                        wp[2] - fwd[2] * 0.9 * sc)
            j = 0.12 * sc
            p = (base[0] + random.uniform(-j, j), base[1] + random.uniform(-j, j), base[2] + random.uniform(-j, j))
            up = 0.6 if kind == "fire" else (-0.4 if kind == "crow" else 0.1)
            v = (random.uniform(-0.3, 0.3), up + random.uniform(-0.2, 0.2), random.uniform(-0.3, 0.3))
            c = rgba(random.choice(cols))
            a = 0.35 if kind == "wind" else (0.8 if kind != "dust" else 0.4)
            sz = size * sc * random.uniform(0.75, 1.3)
            sink.batch.add(mesh, p, life * random.uniform(0.7, 1.2), v, -0.5 if kind == "crow" else 0.0, 0.8,
                           sz, sz * (0.1 if kind != "crow" else 0.9), c, a, random.uniform(-200, 200))
            if kind == "fire" and random.random() < 0.18:
                sink.batch.add("sphere", p, 0.5, (0, 0.4, 0), 0.0, 0.5, 0.55 * sc, 0.1 * sc, c, 0.35, 0)


def sunburst_mesh(rays=14, inner=0.06):
    """Плоский «веер лучей» в плоскости XY (для вылупления редких птиц)."""
    verts, tris, cols = [], [], []
    for i in range(rays):
        a0 = (i / rays) * math.tau
        a1 = a0 + math.tau / rays * 0.42
        am = (a0 + a1) / 2
        base = len(verts)
        verts += [(math.cos(am) * inner, math.sin(am) * inner, 0), (math.cos(a0) * 0.5, math.sin(a0) * 0.5, 0),
                  (math.cos(a1) * 0.5, math.sin(a1) * 0.5, 0)]
        cols += [Color(1, 1, 1, 1), Color(1, 1, 1, 0), Color(1, 1, 1, 0)]
        tris += [base, base + 1, base + 2]
    return Mesh(vertices=verts, triangles=tris, colors=cols, mode="triangle")


def render_root():
    from ursina import application as _app
    return _app.base.render


# ═══════════════════════════════════════════════════════════════════════════
#  ЯЙЦО, ГНЕЗДО, ПОДИУМ, НЕБО
# ═══════════════════════════════════════════════════════════════════════════

class EggModel(Entity):
    """Яйцо с пятнами и поэтапными трещинами (растут и добавляются новые)."""

    def __init__(self, parent=None, shell="#e9e1cf", spots="#b8a98a", **kw):
        super().__init__(parent=parent if parent is not None else scene, **kw)
        self.body = E(MeshBuilder().add("egg", (0, 0.66, 0), 1.0, color="#ffffff").build(), parent=self)
        rng = random.Random(7)
        sb = MeshBuilder()
        self._spot_pts = []
        for _ in range(14):
            th = rng.uniform(0, math.tau)
            y = rng.uniform(-0.45, 0.45)
            taper = 1.0 - 0.22 * max(0.0, y / 0.5)
            r = math.sqrt(max(0.0, 0.25 - y * y)) * taper
            p = (math.sin(th) * r * 1.01, 0.66 + y * 1.32, math.cos(th) * r * 1.01)
            sb.add("sphere", p, (0.12, 0.09, 0.12), rot=(0, math.degrees(th), 0), color="#ffffff")
        self.spots = E(sb.build(), parent=self)
        self.cracks = []
        self._make_cracks(rng)
        self.cur_shell = rgba(shell)
        self.cur_spots = rgba(spots)
        self.tgt_shell = self.cur_shell
        self.tgt_spots = self.cur_spots
        self.glow = E(MeshBuilder().add("sphere_hi", (0, 0.66, 0), 1.0, color="#ffffff").build(), parent=self,
                      scale=(1.25, 1.2, 1.25), emissive=1.0, alpha=0.0)
        make_additive(self.glow)
        self.glow_col = rgba(shell)
        self.glow_a = 0.0
        self.set_crack(0.0)
        self._apply_colors()

    def _surface_point(self, th, y):
        taper = 1.0 - 0.22 * max(0.0, y / 0.5)
        r = math.sqrt(max(0.0, 0.25 - y * y)) * taper * 1.02
        return np.array([math.sin(th) * r, 0.66 + y * 1.32, math.cos(th) * r])

    def _make_cracks(self, rng):
        """8 трещин-ломаных; каждая — цепочка отрезков (сущностей) по поверхности."""
        for ci in range(8):
            th = rng.uniform(0, math.tau)
            y = rng.uniform(-0.05, 0.3)
            segs = []
            prev = self._surface_point(th, y)
            for si in range(6):
                th += rng.uniform(-0.35, 0.35)
                y += rng.choice([-1, 1]) * rng.uniform(0.04, 0.09)
                y = D.clamp(y, -0.38, 0.42)
                p = self._surface_point(th, y)
                mb = MeshBuilder().add_segment(prev, p, 0.035, "#1b1410")
                e = E(mb.build(), parent=self, emissive=0.0)
                e.visible = False
                segs.append(e)
                prev = p
            self.cracks.append(segs)

    def set_crack(self, k):
        """k 0..1: больше трещин и длиннее."""
        n = len(self.cracks)
        for i, segs in enumerate(self.cracks):
            start = i / n * 0.85
            local = D.clamp((k - start) / 0.35, 0.0, 1.0)
            shown = int(round(local * len(segs)))
            for j, s in enumerate(segs):
                s.visible = j < shown
        self.glow_a = 0.45 * k

    def set_colors(self, shell, spots, glow=None, instant=False):
        self.tgt_shell = rgba(shell)
        self.tgt_spots = rgba(spots)
        self.glow_col = rgba(glow or shell)
        if instant:
            self.cur_shell = self.tgt_shell
            self.cur_spots = self.tgt_spots
        self._apply_colors()

    def _apply_colors(self):
        self.body.color = Color(*self.cur_shell)
        self.spots.color = Color(*self.cur_spots)
        g = self.glow_col
        self.glow.color = Color(g[0], g[1], g[2], self.glow_a)

    def update(self):
        dt = min(0.05, max(0.0, getattr(__import__("ursina").time, "dt", 0.016)))
        k = min(1.0, dt * 6)
        self.cur_shell = tuple(a + (b - a) * k for a, b in zip(self.cur_shell, self.tgt_shell))
        self.cur_spots = tuple(a + (b - a) * k for a, b in zip(self.cur_spots, self.tgt_spots))
        self._apply_colors()


def build_nest(parent):
    mb = MeshBuilder()
    rng = random.Random(11)
    mb.add("hemi", (0, 0.32, 0), (1.8, 0.9, 1.8), (180, 0, 0), color="#3b2a1a")
    for ring in range(3):
        R = 0.78 + ring * 0.12
        y = 0.12 + ring * 0.1
        for i in range(22):
            a = i / 22 * math.tau + ring * 0.3
            p = np.array([math.sin(a) * R, y, math.cos(a) * R])
            d = np.array([math.cos(a), rng.uniform(-0.25, 0.25), -math.sin(a)])
            mb.add_segment(p - d * 0.28, p + d * 0.28, 0.07,
                           rng.choice(["#7a5230", "#8b6136", "#6b4423", "#9a7040"]), prim="box")
    mb.add("torus", (0, 0.24, 0), (2.0, 1.6, 2.0), color="#7a5230")
    return E(mb.build(), parent=parent)


def build_podium(parent, radius=1.6, accent=None):
    accent = accent or UI["cyan"]
    mb = MeshBuilder()
    mb.add("cyl12", (0, -0.6, 0), (radius * 2.5, 0.25, radius * 2.5), color="#121a2e")
    mb.add("cyl12", (0, -0.35, 0), (radius * 2.2, 0.2, radius * 2.2), color="#18223a")
    mb.add("cyl12", (0, -0.15, 0), (radius * 2.0, 0.15, radius * 2.0), color="#22304d")
    root = E(mb.build(), parent=parent)
    rim = E(MeshBuilder().add("ring_thin", (0, 0.003, 0), (radius * 1.0, 1, radius * 1.0), color=accent).build(),
            parent=root, emissive=1.0)
    rim2 = E(MeshBuilder().add("ring_thin", (0, -0.34, 0), (radius * 1.24, 1, radius * 1.24), color=accent).build(),
             parent=root, emissive=1.0, alpha=0.6)
    root.rim = rim
    root.rim2 = rim2
    return root


def build_sky(parent=None, top="#1e3a8a", bottom="#fb923c", horizon=None, radius=600.0):
    """Градиентное небо: сфера с вершинными цветами, без тумана и освещения."""
    V, Tr = _prim_sphere(10, 16)
    V = V * (radius * 2)
    cols = []
    for v in V:
        k = D.clamp(v[1] / radius, -1.0, 1.0)
        if k >= 0:
            kk = k ** 0.55
            cc = lerp_rgba(horizon or bottom, top, kk)
        else:
            cc = lerp_rgba(horizon or bottom, D.shade(bottom, -0.35), min(1.0, -k * 2))
        cols.append(cc)
    mb = MeshBuilder().add_raw(V, Tr, cols)
    sky = E(mb.build(), parent=parent if parent is not None else scene, emissive=1.0, fog=False)
    sky.setBin("background", 0)
    sky.setDepthWrite(False)
    return sky


# ═══════════════════════════════════════════════════════════════════════════
#  ДЕКОР КАРТ (пишут в MeshBuilder, возвращают коллайдеры)
#  коллайдеры: ("box", minx, miny, minz, maxx, maxy, maxz) / ("cyl", x, z, r, y0, y1)
# ═══════════════════════════════════════════════════════════════════════════

def deco_building(mb, glow, x, z, w, d, h, color, rng, base_y=0.0, roof="flat", windows=True,
                  lit=0.25, window_col="#fde68a", dark_window="#1f2937"):
    cols = [("box", x - w / 2, base_y, z - d / 2, x + w / 2, base_y + h, z + d / 2)]
    mb.add("box", (x, base_y + h / 2, z), (w, h, d), color=color)
    mb.add("box", (x, base_y + h + 0.25, z), (w + 0.4, 0.5, d + 0.4), color=D.shade(color, -0.2))
    if windows:
        floors = int(h // 3.2)
        for f in range(1, floors):
            y = base_y + f * 3.2 + 0.2
            for face in range(4):
                if face < 2:
                    nx = int(w // 3)
                    for i in range(nx):
                        wx = x - w / 2 + (i + 0.5) * w / nx
                        wz = z + (d / 2 + 0.03) * (1 if face == 0 else -1)
                        tgt = glow if (glow is not None and rng.random() < lit) else mb
                        tgt.add("box", (wx, y, wz), (1.1, 1.4, 0.08),
                                color=window_col if tgt is glow else dark_window)
                else:
                    nz = int(d // 3)
                    for i in range(nz):
                        wz = z - d / 2 + (i + 0.5) * d / nz
                        wx = x + (w / 2 + 0.03) * (1 if face == 2 else -1)
                        tgt = glow if (glow is not None and rng.random() < lit) else mb
                        tgt.add("box", (wx, y, wz), (0.08, 1.4, 1.1),
                                color=window_col if tgt is glow else dark_window)
    top = base_y + h + 0.5
    if roof == "pitched":
        mb.add("wedge", (x, top, z), (w + 0.6, min(5.0, w * 0.4), d + 0.6), color=D.shade(color, -0.35))
    elif roof == "dome":
        r = min(w, d) * 0.45
        mb.add("hemi", (x, top, z), (r * 2, r * 1.6, r * 2), color=D.shade(color, 0.15))
        cols.append(("cyl", x, z, r, top, top + r * 0.8))
    else:
        if rng.random() < 0.6:
            ax, az = x + rng.uniform(-w / 3, w / 3), z + rng.uniform(-d / 3, d / 3)
            mb.add("box", (ax, top + 0.6, az), (2.0, 1.2, 1.6), color="#9ca3af")
            cols.append(("box", ax - 1, top, az - 0.8, ax + 1, top + 1.2, az + 0.8))
        if rng.random() < 0.35:
            ax, az = x + rng.uniform(-w / 3, w / 3), z + rng.uniform(-d / 3, d / 3)
            mb.add("cyl", (ax, top, az), (0.12, 4.5, 0.12), color="#d1d5db")
            mb.add("box", (ax, top + 4.0, az), (1.6, 0.08, 0.08), color="#d1d5db")
    return cols


def deco_water_tower(mb, x, y, z):
    for sx, sz in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        mb.add("cyl", (x + sx * 0.9, y, z + sz * 0.9), (0.18, 3.0, 0.18), color="#57534e")
    mb.add("cyl8", (x, y + 3.0, z), (3.0, 2.6, 3.0), color="#92400e")
    mb.add("cone8", (x, y + 5.6, z), (3.2, 1.2, 3.2), color="#78350f")
    return [("cyl", x, z, 1.6, y, y + 6.8)]


def deco_pine(mb, x, y, z, h, color="#166534", trunk="#4a3222", snow=False):
    mb.add("cyl", (x, y, z), (h * 0.07, h * 0.3, h * 0.07), color=trunk)
    for i in range(3):
        r = h * (0.42 - i * 0.1)
        yy = y + h * (0.22 + i * 0.22)
        mb.add("cone", (x, yy, z), (r * 2, h * 0.42, r * 2), color=D.shade(color, 0.05 * i))
    return [("cyl", x, z, h * 0.2, y, y + h * 0.95)]


def deco_tree(mb, x, y, z, h, color="#4d7c0f", trunk="#5b3a24", rng=None):
    rng = rng or random
    mb.add("cyl", (x, y, z), (h * 0.1, h * 0.55, h * 0.1), color=trunk)
    for i in range(3):
        ox, oz = rng.uniform(-0.25, 0.25) * h, rng.uniform(-0.25, 0.25) * h
        s = h * rng.uniform(0.45, 0.62)
        mb.add("sphere", (x + ox, y + h * (0.6 + 0.12 * i), z + oz), (s, s * 0.85, s),
               color=D.shade(color, rng.uniform(-0.12, 0.1)))
    return [("cyl", x, z, h * 0.35, y, y + h)]


def deco_palm(mb, x, y, z, h, rng=None):
    rng = rng or random
    lean_x, lean_z = rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25)
    prev = np.array([x, y, z])
    segs = 6
    for i in range(1, segs + 1):
        k = i / segs
        p = np.array([x + lean_x * h * k * k, y + h * k, z + lean_z * h * k * k])
        mb.add_segment(prev, p, 0.45 - 0.03 * i, "#8b6b3e" if i % 2 else "#7a5a32", prim="box")
        prev = p
    top = prev
    for i in range(7):
        a = i / 7 * 360 + rng.uniform(-10, 10)
        mb.add("feather", top, (2.4, 1.0, h * 0.42), (rng.uniform(15, 35), a, 0),
               color=rng.choice(["#3f7d20", "#4d9124", "#356b1c"]))
    mb.add("sphere", top - (0, 0.3, 0), 0.7, color="#6b4a22")
    return [("cyl", x, z, 0.5, y, y + h)]


def deco_rock(mb, x, y, z, s, color="#78716c", rng=None):
    rng = rng or random
    mb.add("sphere", (x, y + s * 0.25, z), (s * rng.uniform(0.9, 1.4), s * rng.uniform(0.6, 0.9),
                                            s * rng.uniform(0.9, 1.3)),
           (rng.uniform(-10, 10), rng.uniform(0, 360), rng.uniform(-10, 10)), color=color)
    return [("cyl", x, z, s * 0.55, y, y + s * 0.6)]


def deco_mesa(mb, x, y, z, r, h, colors, rng=None):
    rng = rng or random
    layers = 3
    hh = h / layers
    for i in range(layers):
        rr = r * (1.0 - 0.08 * i)
        mb.add("cyl8", (x, y + i * hh, z), (rr * 2, hh + 0.02, rr * 2), (0, rng.uniform(0, 45), 0),
               color=colors[i % len(colors)])
    mb.add("cyl8", (x, y + h, z), (r * 1.7, 0.6, r * 1.7), color=D.shade(colors[0], 0.1))
    return [("cyl", x, z, r * 0.95, y - 2, y + h + 0.6)]


def deco_mushroom(mb, glow, x, y, z, s, cap_col, rng=None):
    mb.add("cyl", (x, y, z), (s * 0.25, s * 0.8, s * 0.25), color="#e5e7eb")
    glow.add("hemi", (x, y + s * 0.75, z), (s * 1.2, s * 0.6, s * 1.2), color=cap_col)
    for i in range(3):
        a = i * 2.1
        glow.add("sphere", (x + math.sin(a) * s * 0.3, y + s * 1.0, z + math.cos(a) * s * 0.3), s * 0.12,
                 color="#ffffff")
    return [("cyl", x, z, s * 0.5, y, y + s * 1.1)] if s > 1.2 else []


def deco_lamp(mb, glow, x, y, z, h=6.0, head_col="#fde68a", arm_dir=(1, 0)):
    mb.add("cyl", (x, y, z), (0.22, h, 0.22), color="#334155")
    ax, az = arm_dir
    mb.add("box", (x + ax * 0.6, y + h, z + az * 0.6), (0.15 + abs(ax) * 1.1, 0.15, 0.15 + abs(az) * 1.1),
           color="#334155")
    glow.add("box", (x + ax * 1.1, y + h - 0.2, z + az * 1.1), (0.7, 0.3, 0.7), color=head_col)
    return [("cyl", x, z, 0.3, y, y + h)]


def deco_wagon(mb, glow, x, y, z, length, color, along="x", windows=True, kind="passenger"):
    w, hgt = 3.0, 3.6
    if along == "x":
        sx, sz = length, w
    else:
        sx, sz = w, length
    mb.add("box", (x, y + 1.0 + hgt / 2, z), (sx, hgt, sz), color=color)
    mb.add("box", (x, y + 1.0 + hgt + 0.2, z), (sx * 0.98, 0.4, sz * 0.9), color=D.shade(color, -0.3))
    mb.add("box", (x, y + 0.6, z), (sx * 0.9, 0.6, sz * 0.8), color="#1f2937")
    nwheels = max(2, int(length // 4))
    for i in range(nwheels):
        k = (i + 0.5) / nwheels - 0.5
        for side in (1, -1):
            if along == "x":
                p = (x + k * length * 0.85, y + 0.5, z + side * (w / 2 - 0.2))
                mb.add("cyl8", p, (1.0, 0.25, 1.0), (90, 0, 0), color="#111827")
            else:
                p = (x + side * (w / 2 - 0.2), y + 0.5, z + k * length * 0.85)
                mb.add("cyl8", p, (1.0, 0.25, 1.0), (0, 0, 90), color="#111827")
    if windows and kind == "passenger":
        n = int(length // 2.2)
        for i in range(n):
            k = (i + 0.5) / n - 0.5
            for side in (1, -1):
                if along == "x":
                    glow.add("box", (x + k * length * 0.9, y + 3.2, z + side * (w / 2 + 0.02)), (1.2, 1.0, 0.05),
                             color="#fef3c7")
                else:
                    glow.add("box", (x + side * (w / 2 + 0.02), y + 3.2, z + k * length * 0.9), (0.05, 1.0, 1.2),
                             color="#fef3c7")
    return [("box", x - sx / 2, y, z - sz / 2, x + sx / 2, y + 1.0 + hgt + 0.4, z + sz / 2)]


def deco_container(mb, x, y, z, color, along="x", length=12.0):
    sx, sz = (length, 2.5) if along == "x" else (2.5, length)
    mb.add("box", (x, y + 1.3, z), (sx, 2.6, sz), color=color)
    for i in range(int(length // 1.2)):
        k = (i + 0.5) / int(length // 1.2) - 0.5
        if along == "x":
            mb.add("box", (x + k * length, y + 1.3, z), (0.1, 2.5, sz + 0.06), color=D.shade(color, -0.2))
        else:
            mb.add("box", (x, y + 1.3, z + k * length), (sx + 0.06, 2.5, 0.1), color=D.shade(color, -0.2))
    return [("box", x - sx / 2, y, z - sz / 2, x + sx / 2, y + 2.6, z + sz / 2)]


def deco_pylon(mb, x, y, z, h, yaw=0.0):
    """Опора ЛЭП (решётчатая). Возвращает (коллайдеры, точки крепления проводов)."""
    base = 2.2
    top = 0.6
    R = rot_mat(0, yaw, 0)

    def P(px, py, pz):
        v = R @ np.array([px, py, pz])
        return np.array([x, y, z]) + v

    legs = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
    for sx, sz in legs:
        mb.add_segment(P(sx * base, 0, sz * base), P(sx * top, h, sz * top), 0.25, "#6b7280")
    for k in range(5):
        f0, f1 = k / 5, (k + 1) / 5
        b0 = base + (top - base) * f0
        b1 = base + (top - base) * f1
        y0, y1 = h * f0, h * f1
        for (ax, az), (bx, bz) in (((1, 1), (-1, 1)), ((1, -1), (-1, -1)), ((1, 1), (1, -1)), ((-1, 1), (-1, -1))):
            mb.add_segment(P(ax * b0, y0, az * b0), P(bx * b1, y1, bz * b1), 0.1, "#9ca3af")
    arm_y = h * 0.82
    arm_w = 6.0
    mb.add_segment(P(-arm_w, arm_y, 0), P(arm_w, arm_y, 0), 0.3, "#6b7280")
    mb.add_segment(P(-arm_w * 0.6, h, 0), P(arm_w * 0.6, h, 0), 0.25, "#6b7280")
    attach = []
    for ax_, ay_ in ((-arm_w, arm_y), (arm_w, arm_y), (0.0, h + 0.1)):
        p = P(ax_, ay_ - 0.8, 0)
        mb.add("cyl", tuple(p), (0.2, 0.8, 0.2), color="#e5e7eb")
        attach.append(p)
    cols = [("cyl", x, z, base * 0.9, y, y + h)]
    return cols, attach


def deco_wire(mb, a, b, sag=2.0, n=10, thick=0.09, color="#1f2937"):
    """Провод с провисом. Возвращает список отрезков (для посадки)."""
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    pts = []
    for i in range(n + 1):
        k = i / n
        p = a + (b - a) * k
        p[1] -= sag * 4 * k * (1 - k)
        pts.append(p)
    segs = []
    for i in range(n):
        mb.add_segment(pts[i], pts[i + 1], thick, color)
        segs.append((pts[i].copy(), pts[i + 1].copy()))
    return segs


def deco_fence(mb, a, b, h=2.2, color="#64748b"):
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    L = float(np.linalg.norm(b - a))
    n = max(1, int(L // 3))
    for i in range(n + 1):
        p = a + (b - a) * (i / n)
        mb.add("box", (p[0], h / 2, p[2]), (0.15, h, 0.15), color=color)
    for yy in (h * 0.45, h * 0.95):
        mb.add_segment(a + (0, yy, 0), b + (0, yy, 0), 0.08, D.shade(color, 0.2))
    return [("box", min(a[0], b[0]) - 0.1, 0, min(a[2], b[2]) - 0.1, max(a[0], b[0]) + 0.1, h, max(a[2], b[2]) + 0.1)]


def deco_arch(mb, x, z, w, h, depth, yaw, color):
    R = rot_mat(0, yaw, 0)

    def P(px, py, pz):
        return tuple(np.array([x, 0, z]) + R @ np.array([px, py, pz]))

    pw = w * 0.18
    cols = []
    for sx in (1, -1):
        mb.add("box", P(sx * (w / 2 - pw / 2), h * 0.35, 0), (pw, h * 0.7, depth), (0, yaw, 0), color=color)
        cx, _, cz = P(sx * (w / 2 - pw / 2), 0, 0)
        cols.append(("cyl", cx, cz, max(pw, depth) * 0.7, 0, h * 0.7))
    segs = 7
    r = w / 2 - pw / 2
    prev = None
    for i in range(segs + 1):
        a = math.pi * i / segs
        p = np.array(P(math.cos(a) * r, h * 0.7 + math.sin(a) * r * 0.6, 0))
        if prev is not None:
            mb.add_segment(prev, p, pw * 0.9, D.shade(color, -0.05))
        prev = p
    mb.add("box", P(0, h + 0.3, 0), (w, 0.6, depth), (0, yaw, 0), color=D.shade(color, -0.15))
    return cols


def deco_awning(mb, x, y, z, w, d, color, yaw=0.0):
    mb.add("box", (x, y, z), (w, 0.12, d), (12, yaw, 0), color=color)
    for sx in (1, -1):
        p = np.array([x, 0, z]) + rot_mat(0, yaw, 0) @ np.array([sx * w * 0.45, 0, d * 0.45])
        mb.add("cyl", (p[0], 0, p[2]), (0.12, y, 0.12), color="#57534e")
    return []


def deco_well(mb, x, z):
    mb.add("cyl12", (x, 0, z), (4.0, 1.1, 4.0), color="#c9a66b")
    mb.add("cyl12", (x, 1.05, z), (3.2, 0.1, 3.2), color="#1e3a5f")
    for sx in (1, -1):
        mb.add("box", (x + sx * 1.7, 2.0, z), (0.25, 2.2, 0.25), color="#7a5230")
    mb.add("wedge", (x, 3.1, z), (4.2, 1.2, 1.6), (0, 90, 0), color="#9a3412")
    return [("cyl", x, z, 2.1, 0, 1.2)]


def deco_statue_base(mb, x, z, s=3.0, color="#a8a29e"):
    mb.add("box", (x, s * 0.25, z), (s * 2.2, s * 0.5, s * 2.2), color=D.shade(color, -0.1))
    mb.add("box", (x, s * 0.75, z), (s * 1.6, s * 0.5, s * 1.6), color=color)
    mb.add("box", (x, s * 1.15, z), (s * 1.3, s * 0.3, s * 1.3), color=D.shade(color, 0.1))
    return [("box", x - s * 1.1, 0, z - s * 1.1, x + s * 1.1, s * 1.3, z + s * 1.1)]


# ── ломающиеся объекты и пикапы (отдельные сущности) ───────────────────────

def make_breakable_model(kind, parent=None):
    mb = MeshBuilder()
    if kind == "crate":
        mb.add("box", (0, 0.7, 0), 1.4, color="#a16207")
        for sx in (1, -1):
            mb.add("box", (sx * 0.66, 0.7, 0), (0.1, 1.42, 1.42), color="#713f12")
            mb.add("box", (0, 0.7, sx * 0.66), (1.42, 1.42, 0.1), color="#713f12")
        mb.add("box", (0, 0.7, 0.71), (1.5, 0.14, 0.05), (0, 0, 45), color="#854d0e")
    elif kind == "barrel":
        mb.add("cyl8", (0, 0, 0), (1.1, 1.5, 1.1), color="#7c2d12")
        for yy in (0.25, 1.2):
            mb.add("cyl8", (0, yy, 0), (1.16, 0.1, 1.16), color="#374151")
        mb.add("cyl8", (0, 1.5, 0), (0.9, 0.04, 0.9), color="#9a3412")
    else:  # tv
        mb.add("box", (0, 0.55, 0), (1.3, 1.0, 0.9), color="#334155")
        mb.add("box", (0, 0.58, 0.46), (1.05, 0.78, 0.04), color="#0f172a")
        mb.add("box", (0, 0.58, 0.47), (0.95, 0.68, 0.03), color="#38bdf8")
        mb.add("cyl", (0.25, 1.05, 0), (0.04, 0.6, 0.04), (0, 0, 25), color="#9ca3af")
        mb.add("cyl", (-0.25, 1.05, 0), (0.04, 0.6, 0.04), (0, 0, -25), color="#9ca3af")
    return E(mb.build(), parent=parent if parent is not None else scene)


def make_pickup_model(kind, parent=None):
    mb = MeshBuilder()
    em = 0.45
    if kind == "feather":
        mb.add("feather", (0, 0.2, -0.5), (1.2, 1.0, 1.1), (-60, 0, 0), color="#fbbf24")
        mb.add("box", (0, 0.2, 0), (0.05, 1.1, 0.05), (-30, 0, 0), color="#fde68a")
    elif kind == "medkit":
        mb.add("box", (0, 0, 0), (0.9, 0.7, 0.5), color="#f8fafc")
        mb.add("box", (0, 0, 0.26), (0.5, 0.16, 0.04), color="#22c55e")
        mb.add("box", (0, 0, 0.26), (0.16, 0.5, 0.04), color="#22c55e")
    elif kind == "stamina":
        mb.add("cyl8", (0, -0.4, 0), (0.5, 0.8, 0.5), color="#0891b2")
        mb.add("box", (0, 0.0, 0.26), (0.12, 0.45, 0.03), (0, 0, 20), color="#fde047")
    else:  # shield
        mb.add("sphere_hi", (0, 0, 0), 0.9, color="#93c5fd")
        em = 0.6
    e = E(mb.build(), parent=parent if parent is not None else scene, emissive=em)
    return e


# ═══════════════════════════════════════════════════════════════════════════
#  ЭФФЕКТЫ
# ═══════════════════════════════════════════════════════════════════════════

class _FX:
    __slots__ = ("e", "m", "kind", "t", "life", "vel", "grav", "drag", "s0", "s1", "c", "a0", "spin", "mesh")


_PVS = """#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
in vec4 p3d_Vertex;
in vec4 p3d_Color;
in vec2 p3d_MultiTexCoord0;
out vec4 vcol;
out vec2 uv;
out vec3 wpos;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    wpos = (p3d_ModelMatrix * p3d_Vertex).xyz;
    vcol = p3d_Color;
    uv = p3d_MultiTexCoord0;
}
"""

_PFS = """#version 140
uniform sampler2D p3d_Texture0;
uniform mat4 p3d_ViewMatrixInverse;
uniform vec4 fog_col;
uniform float fog_density;
in vec4 vcol;
in vec2 uv;
in vec3 wpos;
out vec4 fragColor;
void main() {
    vec4 c = texture(p3d_Texture0, uv) * vcol;
    if (c.a < 0.01) discard;
    float d = length(p3d_ViewMatrixInverse[3].xyz - wpos);
    float f = 1.0 - exp(-pow(d * fog_density, 2.0));
    fragColor = vec4(mix(c.rgb, fog_col.rgb, clamp(f, 0.0, 1.0)), c.a);
}
"""

# ячейки атласа частиц: 0 — квадратик (low-poly «кубик»), 1 — искра, 2 — перо, 3 — мягкий круг
_FX_CELL = {"box": 0, "cube": 0, "octa": 0, "star2d": 1, "star": 1, "feather": 2,
            "sphere": 3, "sphere_hi": 3, "disc": 3}
_fx_atlas = {}


def _particle_atlas():
    """Атлас 128×128 (2×2 ячейки), рисуется PIL один раз."""
    if "tex" in _fx_atlas:
        return _fx_atlas["tex"]
    from PIL import Image, ImageDraw, ImageFilter
    S = 64
    img = Image.new("RGBA", (S * 2, S * 2), (255, 255, 255, 0))
    # 0: квадрат с чуть светлым центром
    c0 = Image.new("RGBA", (S, S), (255, 255, 255, 0))
    d = ImageDraw.Draw(c0)
    d.rectangle([6, 6, S - 7, S - 7], fill=(205, 205, 205, 255))
    d.rectangle([14, 14, S - 15, S - 15], fill=(255, 255, 255, 255))
    img.paste(c0, (0, 0))
    # 1: четырёхлучевая искра
    c1 = Image.new("RGBA", (S, S), (255, 255, 255, 0))
    d = ImageDraw.Draw(c1)
    m = S / 2
    d.polygon([(m, 2), (m + 7, m - 7), (S - 2, m), (m + 7, m + 7), (m, S - 2), (m - 7, m + 7), (2, m), (m - 7, m - 7)],
              fill=(255, 255, 255, 255))
    c1 = c1.filter(ImageFilter.GaussianBlur(0.8))
    img.paste(c1, (S, 0))
    # 2: перо (опахало + стержень)
    c2 = Image.new("RGBA", (S, S), (255, 255, 255, 0))
    d = ImageDraw.Draw(c2)
    d.polygon([(m, 2), (m + 13, 18), (m + 11, 44), (m, S - 4), (m - 11, 44), (m - 13, 18)], fill=(236, 236, 236, 255))
    for k in range(6):
        y = 12 + k * 7
        d.line([(m, y + 4), (m + 11, y)], fill=(200, 200, 200, 255), width=1)
        d.line([(m, y + 4), (m - 11, y)], fill=(200, 200, 200, 255), width=1)
    d.line([(m, 4), (m, S - 2)], fill=(255, 255, 255, 255), width=2)
    img.paste(c2, (0, S))
    # 3: мягкий круг
    c3 = Image.new("RGBA", (S, S), (255, 255, 255, 0))
    d = ImageDraw.Draw(c3)
    d.ellipse([8, 8, S - 9, S - 9], fill=(255, 255, 255, 255))
    c3 = c3.filter(ImageFilter.GaussianBlur(5))
    img.paste(c3, (S, S))
    img = img.transpose(Image.FLIP_TOP_BOTTOM)
    tex = PandaTexture("bg3_fx_atlas")
    tex.setup2dTexture(S * 2, S * 2, PandaTexture.T_unsigned_byte, PandaTexture.F_rgba)
    r, g, b, a = img.split()
    tex.setRamImageAs(Image.merge("RGBA", (b, g, r, a)).tobytes(), "BGRA")
    tex.setMinfilter(SamplerState.FT_linear_mipmap_linear)
    tex.setMagfilter(SamplerState.FT_linear)
    tex.setWrapU(SamplerState.WM_clamp)
    tex.setWrapV(SamplerState.WM_clamp)
    _fx_atlas["tex"] = tex
    return tex


def _cell_uvs():
    """(4 ячейки, 6 вершин, uv) — два треугольника на ячейку."""
    out = np.zeros((4, 6, 2), np.float32)
    corners = np.array([(0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)], np.float32)
    for c in range(4):
        u0 = (c % 2) * 0.5
        v0 = 0.5 - (c // 2) * 0.5      # верхний ряд атласа — v 0.5..1
        out[c] = corners * 0.5 + (u0, v0)
    return out


class ParticleBatch:
    """
    Все мелкие частицы (искры, кубики, перья, пыльца, шлейфы) — ОДИН меш,
    который каждый кадр пересобирается numpy-ем: одна отрисовка и ни одной
    Python-сущности на частицу. Раньше каждая частица была Entity с
    отдельным draw call и пятью property-сеттерами Ursina за кадр.
    """
    CORNERS = np.array([(-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1)], np.float32)

    def __init__(self, parent, cap=800):
        self.cap = int(cap)
        self.n = 0
        n = self.cap
        self.pos = np.zeros((n, 3), np.float32)
        self.vel = np.zeros((n, 3), np.float32)
        self.grav = np.zeros(n, np.float32)
        self.drag = np.zeros(n, np.float32)
        self.t = np.zeros(n, np.float32)
        self.life = np.ones(n, np.float32)
        self.s0 = np.zeros(n, np.float32)
        self.s1 = np.zeros(n, np.float32)
        self.col = np.zeros((n, 4), np.float32)     # rgb + начальная альфа
        self.spin = np.zeros(n, np.float32)         # град/с
        self.ang = np.zeros(n, np.float32)          # рад
        self.mote = np.zeros(n, np.bool_)           # альфа по синусу (пыльца)
        self.cell = np.zeros(n, np.int8)
        self.stretch = np.ones(n, np.float32)
        self.uvs = _cell_uvs()
        arr = GeomVertexArrayFormat()
        arr.addColumn(InternalName.getVertex(), 3, Geom.NT_float32, Geom.C_point)
        arr.addColumn(InternalName.getColor(), 4, Geom.NT_float32, Geom.C_color)
        arr.addColumn(InternalName.getTexcoord(), 2, Geom.NT_float32, Geom.C_texcoord)
        fmt = GeomVertexFormat.registerFormat(GeomVertexFormat(arr))
        self.vdata = GeomVertexData("fx", fmt, Geom.UH_dynamic)
        self.vdata.uncleanSetNumRows(6)
        self.prim = GeomTriangles(Geom.UH_dynamic)
        self.prim.setNonindexedVertices(0, 0)
        geom = Geom(self.vdata)
        geom.addPrimitive(self.prim)
        geom.setBounds(OmniBoundingVolume())
        gn = GeomNode("fx_batch")
        gn.addGeom(geom)
        gn.setBounds(OmniBoundingVolume())
        gn.setFinal(True)
        self.np = NodePath(gn)
        self.np.reparentTo(parent)
        self.np.setTexture(_particle_atlas(), 1)
        self.np.setShader(_PARTICLE_SHADER(), 10)
        self.np.setTransparency(TransparencyAttrib.MAlpha)
        self.np.setDepthWrite(False)
        self.np.setTwoSided(True)
        self.np.setLightOff(1)
        self.np.setBin("transparent", 5)

    def add(self, mesh, pos, life, vel, grav, drag, s0, s1, c, alpha, spin, mote=False):
        i = self.n
        if i >= self.cap:
            # переполнение: вытеснить самую «старую» по доле жизни
            i = int(np.argmax(self.t[:self.n] / self.life[:self.n]))
        else:
            self.n += 1
        self.pos[i] = (pos[0], pos[1], pos[2])
        self.vel[i] = (vel[0], vel[1], vel[2])
        self.grav[i] = grav
        self.drag[i] = drag
        self.t[i] = 0.0
        self.life[i] = max(0.01, life)
        self.s0[i] = s0
        self.s1[i] = s1
        self.col[i] = (c[0], c[1], c[2], alpha)
        self.spin[i] = math.radians(spin)
        self.ang[i] = random.uniform(0, math.tau)
        self.mote[i] = mote
        cell = _FX_CELL.get(mesh, 0)
        self.cell[i] = cell
        self.stretch[i] = 1.8 if cell == 2 else 1.0

    def clear(self):
        self.n = 0
        self.prim.setNonindexedVertices(0, 0)

    def step(self, dt, cam_np, cull=None):
        n = self.n
        if n == 0:
            if self.prim.getNumVertices():
                self.prim.setNonindexedVertices(0, 0)
            return
        t = self.t[:n]
        t += dt
        alive = t < self.life[:n]
        if not alive.all():
            idx = np.nonzero(alive)[0]
            m = len(idx)
            for a in (self.pos, self.vel, self.grav, self.drag, self.t, self.life, self.s0, self.s1,
                      self.col, self.spin, self.ang, self.mote, self.cell, self.stretch):
                a[:m] = a[idx]
            self.n = n = m
            if n == 0:
                self.prim.setNonindexedVertices(0, 0)
                return
        pos, vel = self.pos[:n], self.vel[:n]
        vel[:, 1] += self.grav[:n] * dt
        vel *= np.maximum(0.0, 1.0 - self.drag[:n] * dt)[:, None]
        pos += vel * dt
        self.ang[:n] += self.spin[:n] * dt
        k = self.t[:n] / self.life[:n]
        size = (self.s0[:n] + (self.s1[:n] - self.s0[:n]) * k) * 0.5
        a0 = self.col[:n, 3]
        alpha = np.where(self.mote[:n], a0 * np.sin(k * math.pi), a0 * (1.0 - k))
        q = cam_np.getQuat(self.np.getParent())
        R = np.array(q.getRight(), np.float32)
        U = np.array(q.getUp(), np.float32)
        ang = self.ang[:n]
        ca, sa = np.cos(ang)[:, None], np.sin(ang)[:, None]
        # «кувыркание»: ширина квадратика дышит — похоже на вращающийся кубик
        wob = np.where(self.cell[:n] == 0, 0.65 + 0.35 * np.abs(np.cos(ang * 0.7)), 1.0)[:, None]
        r = (ca * R + sa * U) * (size[:, None] * wob)
        u = (-sa * R + ca * U) * (size * self.stretch[:n])[:, None]
        cx = self.CORNERS[:, 0][None, :, None]
        cy = self.CORNERS[:, 1][None, :, None]
        verts = pos[:, None, :] + r[:, None, :] * cx + u[:, None, :] * cy
        out = np.empty((n, 6, 9), np.float32)
        out[:, :, 0:3] = verts
        out[:, :, 3:6] = self.col[:n, None, 0:3]
        out[:, :, 6] = alpha[:, None]
        out[:, :, 7:9] = self.uvs[self.cell[:n]]
        rows = n * 6
        self.vdata.uncleanSetNumRows(rows)
        memoryview(self.vdata.modifyArray(0)).cast("B")[:] = out.tobytes()
        self.prim.setNonindexedVertices(0, rows)


_pshader = {}


def _PARTICLE_SHADER():
    if "s" not in _pshader:
        _pshader["s"] = PandaShader.make(PandaShader.SL_GLSL, _PVS, _PFS)
    return _pshader["s"]


class Effects(Entity):
    """
    Частицы, кольца, вспышки, лучи, молнии. Обновляется через step(dt).
    Мелкие частицы — в ParticleBatch (один меш), крупные формы (кольца, сферы,
    лучи) — пул сущностей.
    """
    BATCH_MESHES = ("box", "cube", "octa", "feather", "sphere", "star2d", "star", "disc")

    def __init__(self, quality=1.0, **kw):
        super().__init__(**kw)
        self.q = quality
        self.items = []
        self.pool = {}
        self.max_items = int(40 + 100 * quality)
        self.time_scale = 1.0
        self.batch = ParticleBatch(self, cap=int(220 + 900 * max(0.0, quality)))

    @property
    def quality(self):
        return self.q

    @quality.setter
    def quality(self, v):
        """Меняется на лету из настроек графики."""
        self.q = max(0.0, float(v))
        self.max_items = int(40 + 100 * self.q)
        cap = int(220 + 900 * self.q)
        if cap != self.batch.cap:
            self.batch.np.removeNode()
            self.batch = ParticleBatch(self, cap=cap)

    def _get(self, mesh):
        lst = self.pool.get(mesh)
        if lst:
            e = lst.pop()
            e.enabled = True
            return e
        e = E(shared_mesh(mesh), parent=self, emissive=1.0, alpha=0.99)
        e.setDepthWrite(False)
        return e

    def _release(self, fx):
        fx.e.enabled = False
        self.pool.setdefault(fx.mesh, []).append(fx.e)

    def _add(self, mesh, pos, life, vel=(0, 0, 0), grav=0.0, drag=0.0, s0=0.2, s1=0.0, c="#ffffff",
             alpha=1.0, spin=0.0, kind="p", rot=None):
        if kind in ("p", "mote") and mesh in self.BATCH_MESHES:
            sz0 = s0[0] if isinstance(s0, (tuple, list, Vec3)) else s0
            sz1 = s1[0] if isinstance(s1, (tuple, list, Vec3)) else s1
            self.batch.add(mesh, pos, life, vel, grav, drag, sz0, sz1, rgba(c), alpha, spin, kind == "mote")
            return None
        if len(self.items) >= self.max_items:
            old = self.items.pop(0)
            self._release(old)
        fx = _FX()
        fx.e = self._get(mesh)
        fx.mesh = mesh
        fx.kind = kind
        fx.t = 0.0
        fx.life = max(0.01, life)
        fx.vel = Vec3(*vel)
        fx.grav = grav
        fx.drag = drag
        fx.s0 = s0 if isinstance(s0, (tuple, list, Vec3)) else (s0, s0, s0)
        fx.s1 = s1 if isinstance(s1, (tuple, list, Vec3)) else (s1, s1, s1)
        fx.c = rgba(c)
        fx.a0 = alpha
        fx.spin = spin
        e = fx.e
        e.setPos(pos[0], pos[1], pos[2])
        if rot is not None:
            e.setHpr(-rot[1], -rot[0], rot[2])
        else:
            e.setHpr(random.uniform(0, 360), random.uniform(0, 360), 0)
        e.setScale(max(1e-4, fx.s0[0]), max(1e-4, fx.s0[1]), max(1e-4, fx.s0[2]))
        # цвет Ursina хранит на дочернем узле модели — туда же и пишем
        fx.m = e.model
        fx.m.setColorScale(fx.c[0], fx.c[1], fx.c[2], alpha)
        self.items.append(fx)
        return fx

    # ── публичные эффекты ────────────────────────────────────────────────
    def burst(self, pos, color, n=12, speed=6.0, life=0.6, size=0.25, gravity=-9.0, up=1.0, spread=1.0,
              colors=None, mesh="box"):
        n = max(1, int(n * self.q))
        for _ in range(n):
            d = Vec3(random.uniform(-1, 1), random.uniform(-0.3, 1) * up, random.uniform(-1, 1))
            if d.length() < 0.01:
                d = Vec3(0, 1, 0)
            d = d.normalized() * speed * random.uniform(0.4, 1.0) * spread
            cc = random.choice(colors) if colors else color
            self._add(mesh, Vec3(*pos), life * random.uniform(0.6, 1.2), d, gravity, 1.5,
                      size * random.uniform(0.6, 1.3), 0.0, cc, 1.0, random.uniform(-400, 400))

    def feathers(self, pos, color, n=8):
        n = max(1, int(n * self.q))
        for _ in range(n):
            d = Vec3(random.uniform(-1, 1), random.uniform(0.2, 1), random.uniform(-1, 1)).normalized() * 3
            self._add("feather", Vec3(*pos), random.uniform(0.9, 1.6), d, -2.0, 2.5, (0.3, 0.3, 0.35), (0.25, 0.25, 0.3),
                      color, 1.0, random.uniform(-200, 200))

    def ring(self, pos, radius, color, life=0.45, y=0.15, alpha=0.9):
        self._add("ring", Vec3(pos[0], pos[1] + y, pos[2]), life, s0=(radius * 0.15, 1, radius * 0.15),
                  s1=(radius, 1, radius), c=color, alpha=alpha, kind="ring", rot=(0, 0, 0))

    def sphere(self, pos, radius, color, life=0.35, alpha=0.5):
        self._add("sphere_hi", Vec3(*pos), life, s0=radius * 0.3, s1=radius * 2, c=color, alpha=alpha,
                  kind="sphere", rot=(0, 0, 0))

    def marker(self, pos, radius, color, life=0.6):
        self._add("ring_thin", Vec3(pos[0], pos[1] + 0.12, pos[2]), life, s0=(radius, 1, radius),
                  s1=(radius * 0.2, 1, radius * 0.2), c=color, alpha=0.95, kind="marker", rot=(0, 0, 0))
        self._add("disc", Vec3(pos[0], pos[1] + 0.08, pos[2]), life, s0=(radius * 2, 1, radius * 2),
                  s1=(radius * 2, 1, radius * 2), c=color, alpha=0.25, kind="marker", rot=(0, 0, 0))

    def beam(self, a, b, width, color, life=0.25):
        a, b = Vec3(*a), Vec3(*b)
        d = b - a
        L = d.length()
        if L < 0.01:
            return
        fx = self._add("box", (a + b) / 2, life, s0=(width, width, L), s1=(0.0, 0.0, L), c=color, alpha=0.95,
                       kind="beam", rot=(0, 0, 0))
        fx.e.look_at(b)

    def lightning(self, a, b, color, life=0.25, width=0.12, jag=1.2):
        a, b = Vec3(*a), Vec3(*b)
        n = 6
        prev = a
        for i in range(1, n + 1):
            k = i / n
            p = a + (b - a) * k
            if i < n:
                p += Vec3(random.uniform(-jag, jag), random.uniform(-jag, jag), random.uniform(-jag, jag))
            self.beam(prev, p, width, color, life)
            prev = p

    def trail(self, pos, color, size=0.15, life=0.3):
        self._add("box", Vec3(*pos), life, s0=size, s1=0.0, c=color, alpha=0.8, spin=200)

    def mote(self, pos, color, size=0.12, life=4.0, vel=(0, 0.3, 0), alpha=0.6, mesh="box"):
        self._add(mesh, Vec3(*pos), life, vel, 0.0, 0.0, size, size * 0.5, color, alpha, 30, kind="mote")

    def shards(self, pos, color, n=14, size=0.3):
        self.burst(pos, color, n, speed=7, life=1.0, size=size, gravity=-14, up=1.4)

    def step(self, dt):
        dt *= self.time_scale
        self.batch.step(dt, camera)
        if not self.items:
            return
        alive = []
        for fx in self.items:
            fx.t += dt
            if fx.t >= fx.life:
                self._release(fx)
                continue
            k = fx.t / fx.life
            e = fx.e
            if fx.kind == "p" or fx.kind == "mote":
                fx.vel.y += fx.grav * dt
                if fx.drag:
                    fx.vel *= max(0.0, 1.0 - fx.drag * dt)
                e.setPos(e.getPos() + fx.vel * dt)
            kk = k if fx.kind != "ring" else 1 - (1 - k) ** 2
            s0, s1 = fx.s0, fx.s1
            e.setScale(max(1e-4, s0[0] + (s1[0] - s0[0]) * kk), max(1e-4, s0[1] + (s1[1] - s0[1]) * kk),
                       max(1e-4, s0[2] + (s1[2] - s0[2]) * kk))
            if fx.kind == "mote":
                a = fx.a0 * math.sin(k * math.pi)
            elif fx.kind == "marker":
                a = fx.a0 * (0.6 + 0.4 * math.sin(fx.t * 20))
            else:
                a = fx.a0 * (1.0 - k)
            c = fx.c
            fx.m.setColorScale(c[0], c[1], c[2], a)
            alive.append(fx)
        self.items = alive

    def clear(self):
        for fx in self.items:
            self._release(fx)
        self.items = []
        self.batch.clear()


# ═══════════════════════════════════════════════════════════════════════════
#  ПРЕВЬЮ ПТИЦ ДЛЯ КАРТОЧЕК (рендер в текстуру с фитом камеры по габаритам)
# ═══════════════════════════════════════════════════════════════════════════

class PreviewRenderer:
    def __init__(self, size=256):
        from ursina import application as _app
        base = _app.base
        self.size = size
        self.ok = False
        self.tex = PandaTexture()
        fbp = FrameBufferProperties()
        fbp.setRgbaBits(8, 8, 8, 8)
        fbp.setDepthBits(24)
        try:
            self.buf = base.win.makeTextureBuffer("bg3_preview", size, size, self.tex, True, fbp)
        except TypeError:
            self.buf = base.win.makeTextureBuffer("bg3_preview", size, size, self.tex, True)
        if self.buf is None:
            return
        self.buf.setClearColor((0, 0, 0, 0))
        self.buf.setClearColorActive(True)
        self.root = NodePath("bg3_preview_root")
        set_lighting(self.root, sun_dir=(0.5, -0.8, 0.6), sun_col="#ffffff", amb_col="#7a84a0",
                     fog_col="#000000", fog_density=0.0)
        self.cam = base.makeCamera(self.buf)
        self.cam.reparentTo(self.root)
        self.lens = PerspectiveLens()
        self.lens.setFov(28)
        self.lens.setNearFar(0.05, 200)
        self.cam.node().setLens(self.lens)
        self.cam.node().setScene(self.root)
        self.holder = Entity()
        self.holder.reparentTo(self.root)
        self.base = base
        self.ok = True

    def render(self, bird_id, skin=0, evolved=False):
        from PIL import Image
        if not self.ok:
            return None
        m = BirdModel(bird_id, skin, evolved, parent=self.holder, particles=False)
        m.rotation_y = -28
        if m.halo is not None:
            m.halo.visible = False
        for lid in m.lids:
            lid.rotation_x = -105
        h = m.height
        r = m.radius
        cy = h * 0.5
        extent = max(h, r * 1.9) * 0.62
        dist = extent / math.tan(math.radians(28 / 2)) * 1.05
        d = Vec3(0.0, 0.32, 1.0).normalized()
        self.cam.setPos(d.x * dist, cy + d.y * dist, d.z * dist)
        self.cam.lookAt(0, cy, 0)
        for _ in range(2):
            self.base.graphicsEngine.renderFrame()
        img = None
        try:
            data = self.tex.getRamImageAs("RGBA")
            if data and len(data) >= self.size * self.size * 4:
                img = Image.frombytes("RGBA", (self.size, self.size), bytes(data))
                img = img.transpose(Image.FLIP_TOP_BOTTOM)
        except Exception:
            img = None
        destroy(m)
        return img

    def close(self):
        try:
            if self.ok:
                self.base.graphicsEngine.removeWindow(self.buf)
                destroy(self.holder)
                self.cam.removeNode()
        except Exception:
            pass
        self.ok = False


def portrait_fallback(bird_id, size=256, evolved=False):
    """Плоский портрет PIL — если рендер в текстуру недоступен."""
    from PIL import Image, ImageDraw
    c = D.bird_colors(bird_id, 0, evolved)
    b = D.get_bird(bird_id)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)

    def C(h):
        r, g, bb = D.hex_to_rgb(h)
        return (int(r * 255), int(g * 255), int(bb * 255), 255)

    s = size
    dr.ellipse([s * 0.22, s * 0.38, s * 0.78, s * 0.9], fill=C(c["body"]))
    dr.ellipse([s * 0.3, s * 0.52, s * 0.66, s * 0.88], fill=C(c["belly"]))
    dr.ellipse([s * 0.34, s * 0.14, s * 0.7, s * 0.5], fill=C(c["body"]))
    dr.ellipse([s * 0.5, s * 0.24, s * 0.62, s * 0.36], fill=(244, 244, 238, 255))
    dr.ellipse([s * 0.55, s * 0.27, s * 0.61, s * 0.34], fill=(18, 18, 24, 255))
    bl = b["shape"]["beak"]["len"]
    dr.polygon([(s * 0.68, s * 0.3), (s * (0.72 + bl * 0.4), s * 0.35), (s * 0.68, s * 0.39)], fill=C(c["beak"]))
    dr.polygon([(s * 0.5, s * 0.22), (s * 0.64, s * 0.25), (s * 0.62, s * 0.21)], fill=(20, 20, 26, 255))
    dr.ellipse([s * 0.15, s * 0.5, s * 0.42, s * 0.72], fill=C(c["wing"]))
    return img


# ═══════════════════════════════════════════════════════════════════════════
#  ЛОГОТИП: собственный «рубленый» шрифт + объём, обводка, свечение, блик
# ═══════════════════════════════════════════════════════════════════════════
#  Глифы — многоугольники на сетке высотой 14 (y вниз). Второй список — «дыры».

_LOGO_GLYPHS = {
    "B": (11, [[(0, 0), (9, 0), (11, 2), (11, 5.5), (10, 7), (11, 8.5), (11, 12), (9, 14), (0, 14)]],
          [[(3, 3), (8, 3), (8, 5.5), (3, 5.5)], [(3, 8.5), (8, 8.5), (8, 11), (3, 11)]]),
    "I": (3, [[(0, 0), (3, 0), (3, 14), (0, 14)]], []),
    "R": (11.5, [[(0, 0), (9, 0), (11, 2), (11, 7), (9.6, 8.6), (11.5, 14), (8.3, 14), (6.8, 9), (3, 9),
                  (3, 14), (0, 14)]],
          [[(3, 3), (8, 3), (8, 6), (3, 6)]]),
    "D": (11, [[(0, 0), (8, 0), (11, 3), (11, 11), (8, 14), (0, 14)]],
          [[(3, 3), (7, 3), (8, 4), (8, 10), (7, 11), (3, 11)]]),
    "G": (11, [[(2, 0), (11, 0), (11, 3), (3, 3), (3, 11), (8, 11), (8, 9), (6, 9), (6, 6.3), (11, 6.3),
                (11, 12), (9, 14), (2, 14), (0, 12), (0, 2)]], []),
    "A": (11, [[(0, 14), (0, 3), (3, 0), (8, 0), (11, 3), (11, 14), (8, 14), (8, 10), (3, 10), (3, 14)]],
          [[(3, 4), (4, 3), (7, 3), (8, 4), (8, 7), (3, 7)]]),
    "M": (14, [[(0, 14), (0, 0), (3, 0), (7, 5), (11, 0), (14, 0), (14, 14), (11, 14), (11, 5.4), (7, 10.2),
                (3, 5.4), (3, 14)]], []),
    "E": (10, [[(0, 0), (10, 0), (10, 3), (3, 3), (3, 5.5), (8, 5.5), (8, 8.5), (3, 8.5), (3, 11), (10, 11),
                (10, 14), (0, 14)]], []),
    "3": (11, [[(0, 0), (9, 0), (11, 2), (11, 5.5), (10, 7), (11, 8.5), (11, 12), (9, 14), (0, 14), (0, 11),
                (8, 11), (8, 8.5), (3.5, 8.5), (3.5, 5.5), (8, 5.5), (8, 3), (0, 3)]], []),
}
_logo_cache = {}

_LOGO_VS = """#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 uv;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    uv = p3d_MultiTexCoord0;
}
"""

_LOGO_FS = """#version 140
uniform sampler2D p3d_Texture0;
uniform vec4 p3d_ColorScale;
uniform float shine;
uniform float aspect;
out vec4 fragColor;
in vec2 uv;
void main() {
    vec4 c = texture(p3d_Texture0, uv) * p3d_ColorScale;
    float x = uv.x * aspect - (1.0 - uv.y) * 0.55;
    float b = exp(-pow((x - shine) * 2.4, 2.0));
    float lum = dot(c.rgb, vec3(0.3, 0.55, 0.15));
    c.rgb += b * 0.65 * smoothstep(0.35, 0.75, lum) * c.a;
    fragColor = c;
}
"""


def title_logo_image(unit=10):
    """PIL-картинка «BIRD GAME 3» собственным шрифтом. Возвращает (img, высота букв в долях картинки)."""
    from PIL import Image, ImageDraw, ImageFilter
    ss = 3                       # суперсэмплинг для гладких краёв
    U = unit * ss
    slant = 0.2                  # курсив
    gap, space = 1.7, 4.6
    big = 1.28                   # «3» крупнее
    words = [("BIRD", 1.0), ("GAME", 1.0), ("3", big)]
    layout = []
    x = 0.0
    for wi, (w, sc) in enumerate(words):
        for ch in w:
            layout.append((ch, x, sc))
            x += _LOGO_GLYPHS[ch][0] * sc + gap
        x += space - gap
    total_w = x - space
    H = 14.0 * big
    pad = 3.2
    wing_pad = 6.5
    W = int((total_w + H * slant + pad * 2 + wing_pad) * U)
    Hpx = int((H + pad * 2) * U)

    def tf(px, py, x0, sc):
        yy = py * sc + (H - 14.0 * sc)          # выравнивание по нижней линии
        return ((pad + x0 + px * sc + (H - yy) * slant) * U, (pad + yy) * U)

    m_main = Image.new("L", (W, Hpx), 0)
    m_big = Image.new("L", (W, Hpx), 0)
    for ch, x0, sc in layout:
        _w, outer, holes = _LOGO_GLYPHS[ch]
        dr = ImageDraw.Draw(m_big if sc > 1.0 else m_main)
        for poly in outer:
            dr.polygon([tf(px, py, x0, sc) for px, py in poly], fill=255)
        for poly in holes:
            dr.polygon([tf(px, py, x0, sc) for px, py in poly], fill=0)
    # крыло за «3»: три пера веером
    m_wing = Image.new("L", (W, Hpx), 0)
    dw = ImageDraw.Draw(m_wing)
    x3 = layout[-1][1]
    cx, cy = tf(7.5, 7.6, x3, big)
    for i, (ang, ln, th) in enumerate(((-18, 9.0, 2.5), (4, 11.0, 2.8), (24, 9.0, 2.4))):
        a = math.radians(ang - 90 + 60)
        ux, uy = math.cos(a), math.sin(a)
        nx, ny = -uy, ux
        L, T = ln * U, th * U
        sx, sy = cx + ux * 3 * U, cy + uy * 3 * U
        pts = [(sx - nx * T * 0.3, sy - ny * T * 0.3), (sx + ux * L * 0.55 - nx * T * 0.6, sy + uy * L * 0.55 - ny * T * 0.6),
               (sx + ux * L, sy + uy * L), (sx + ux * L * 0.55 + nx * T * 0.6, sy + uy * L * 0.55 + ny * T * 0.6),
               (sx + nx * T * 0.3, sy + ny * T * 0.3)]
        dw.polygon(pts, fill=255)
    down = (W // ss, Hpx // ss)
    m_main = np.asarray(m_main.resize(down, Image.LANCZOS), dtype=np.float32) / 255.0
    m_big = np.asarray(m_big.resize(down, Image.LANCZOS), dtype=np.float32) / 255.0
    m_wing = np.asarray(m_wing.resize(down, Image.LANCZOS), dtype=np.float32) / 255.0
    W, Hpx = down
    u = unit
    letters = np.clip(m_main + m_big, 0, 1)
    wing = np.clip(m_wing - letters, 0, 1)

    def shift(a, dx, dy):
        out = np.zeros_like(a)
        h, w = a.shape
        xs, ys = max(dx, 0), max(dy, 0)
        xe, ye = w + min(dx, 0), h + min(dy, 0)
        out[ys:ye, xs:xe] = a[ys - dy:ye - dy, xs - dx:xe - dx]
        return out

    # объём (экструзия вниз-вправо)
    depth = max(3, int(u * 0.9))
    ext = np.zeros_like(letters)
    ext_k = np.zeros_like(letters)
    for k in range(1, depth + 1):
        s = shift(letters, int(round(k * 0.45)), k)
        newer = s > ext
        ext_k = np.where(newer, k / depth, ext_k)
        ext = np.maximum(ext, s)
    body = np.clip(np.maximum(np.maximum(letters, ext), wing), 0, 1)
    # обводка
    ow = max(2, int(u * 0.35))
    body_img = Image.fromarray((body * 255).astype(np.uint8))
    outline = np.asarray(body_img.filter(ImageFilter.MaxFilter(ow * 2 + 1)), dtype=np.float32) / 255.0
    glow = np.asarray(Image.fromarray((outline * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(u * 1.1)), dtype=np.float32) / 255.0
    # градиенты заливки по высоте
    yy = np.linspace(0.0, 1.0, Hpx, dtype=np.float32)[:, None]
    top = pad / (H + pad * 2)
    bot = (pad + H) / (H + pad * 2)
    top_s = (pad + H - 14.0) / (H + pad * 2)
    t_main = np.clip((yy - top_s) / (bot - top_s), 0, 1)
    t_big = np.clip((yy - top) / (bot - top), 0, 1)

    def grad(t, stops):
        r = np.zeros(t.shape + (3,), dtype=np.float32)
        for (p0, c0), (p1, c1) in zip(stops[:-1], stops[1:]):
            k = np.clip((t - p0) / max(1e-6, p1 - p0), 0, 1)[..., None]
            sel = ((t >= p0) & (t <= p1))[..., None]
            r = np.where(sel, np.array(c0) * (1 - k) + np.array(c1) * k, r)
        return r

    def C(h):
        return list(D.hex_to_rgb(h))

    fill_main = grad(t_main, [(0.0, C("#ffffff")), (0.42, C("#bdf4ff")), (0.5, C("#38d6f5")),
                              (1.0, C("#1d4ed8"))])
    fill_big = grad(t_big, [(0.0, C("#fff6c2")), (0.38, C("#ffb84d")), (0.5, C("#ff4fd8")),
                            (1.0, C("#7c3aed"))])
    wing_col = grad(t_big, [(0.0, C("#ffffff")), (0.6, C("#a5f3fc")), (1.0, C("#22d3ee"))])
    ext_col = grad(ext_k, [(0.0, C("#1e3a8a")), (1.0, C("#0b1430"))])
    out_col = np.array(C("#050914"), dtype=np.float32)
    rgb = np.zeros((Hpx, W, 3), dtype=np.float32)
    alpha = np.zeros((Hpx, W), dtype=np.float32)

    def over(col_, a_):
        nonlocal rgb, alpha
        a_ = np.clip(a_, 0, 1)[..., None]
        rgb = rgb * (1 - a_) + col_ * a_
        alpha = alpha + a_[..., 0] * (1 - alpha)

    near3 = np.asarray(Image.fromarray(((m_big + wing) * 127).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(u * 1.6)), dtype=np.float32) / 255.0
    gcol = np.where((near3 > 0.01)[..., None], np.array(C("#ff4fd8")), np.array(C("#22d3ee")))
    over(gcol, glow * 0.55)
    over(out_col, outline)
    over(wing_col, wing)
    over(ext_col, ext * (1 - letters))
    over(fill_main, m_main)
    over(fill_big, m_big)
    # фаска: светлый верхний край и тёмный нижний внутри букв
    bev = max(1, int(u * 0.22))
    hi = np.clip(letters - shift(letters, 0, bev), 0, 1)
    lo = np.clip(letters - shift(letters, 0, -bev), 0, 1)
    over(np.array([1.0, 1.0, 1.0]), hi * 0.75)
    over(np.array(C("#0b1430")), lo * 0.45)
    # «скоростной» разрез через нижнюю часть букв
    cut_y = top_s + (bot - top_s) * 0.6
    cut = (np.abs(yy - cut_y) < (0.9 / Hpx * max(1, u * 0.18))).astype(np.float32)
    over(np.array(C("#0b1430")), cut * letters * 0.85)
    img = Image.fromarray(np.dstack([np.clip(rgb, 0, 1) * 255, alpha[..., None] * 255])
                          .astype(np.uint8), "RGBA")
    return img, 14.0 / (H + pad * 2)


def title_logo_texture():
    """Кэшированная текстура логотипа: (Texture, aspect, доля высоты обычной буквы)."""
    if "tex" not in _logo_cache:
        from ursina import Texture
        img, cap = title_logo_image()
        tex = Texture(img)
        try:
            tex._texture.setMinfilter(SamplerState.FT_linear_mipmap_linear)
            tex._texture.setMagfilter(SamplerState.FT_linear)
            tex._texture.setWrapU(SamplerState.WM_clamp)
            tex._texture.setWrapV(SamplerState.WM_clamp)
        except Exception:
            pass
        _logo_cache["tex"] = (tex, img.size[0] / img.size[1], cap)
    return _logo_cache["tex"]


def logo_shader():
    if "sh" not in _logo_cache:
        try:
            _logo_cache["sh"] = PandaShader.make(PandaShader.SL_GLSL, _LOGO_VS, _LOGO_FS)
        except Exception:
            _logo_cache["sh"] = None
    return _logo_cache["sh"]
