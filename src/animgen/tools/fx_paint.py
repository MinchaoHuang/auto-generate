"""特效贴图画笔：用 numpy 按参数画粒子序列帧和拖尾贴图（不用任何第三方素材，也不调用模型）。

跑在 Blender 自带的 Python 里（有 numpy），由 scripts/vfx_textures.py 调用；规格见 library/vfx_textures/textures.json。
所有贴图都是灰度 + 透明：形状和明暗在贴图里，颜色由运行时的元素调色板乘上去，一张图能给任何颜色用。

坐标：粒子格子里 x 向右、y 向上，范围 [-1, 1]，超出 0.92 的部分渐隐（格子之间留空，防止缩小时串到邻格）。
拖尾贴图：图的“高”沿着拖尾方向（上 = 尾巴，下 = 手），“宽”横跨拖尾（2026-12-22 在 Studio 里用 Beam 实测的方向）。
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

import numpy as np

TAU = math.tau


# ---------------------------------------------------------------- 小工具
def sstep(a, b, x):
    t = np.clip((x - a) / (b - a + 1e-9), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * t


class Noise:
    """二维梯度噪声，可按整数周期首尾相接。返回约 [0, 1]。"""

    def __init__(self, seed: int):
        r = np.random.default_rng(seed)
        ang = r.uniform(0, TAU, 256)
        self.g = np.stack([np.cos(ang), np.sin(ang)], -1)
        self.p = np.concatenate([r.permutation(256)] * 3)

    def __call__(self, x, y, px=256, py=256):
        x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
        xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
        xf, yf = x - xi, y - yi

        def corner(i, j):
            h = self.p[self.p[(xi + i) % px % 256] + (yi + j) % py % 256]
            g = self.g[h]
            return g[..., 0] * (xf - i) + g[..., 1] * (yf - j)

        u = xf * xf * xf * (xf * (xf * 6 - 15) + 10)
        v = yf * yf * yf * (yf * (yf * 6 - 15) + 10)
        n = mix(mix(corner(0, 0), corner(1, 0), u), mix(corner(0, 1), corner(1, 1), u), v)
        return np.clip(0.5 + n * 0.75, 0, 1)

    def fbm(self, x, y, octaves=4, px=256, py=256):
        s, a, tot = 0.0, 0.5, 0.0
        for o in range(octaves):
            k = 2 ** o
            s = s + a * self(np.asarray(x) * k + 17 * o * (px >= 256), np.asarray(y) * k + 31 * o * (py >= 256), px * k, py * k)
            tot += a
            a *= 0.5
        return s / tot


def seg_dist(x, y, ax, ay, bx, by):
    """到线段的距离，以及投影位置 0..1。"""
    dx, dy = bx - ax, by - ay
    t = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy + 1e-9), 0, 1)
    return np.hypot(x - ax - t * dx, y - ay - t * dy), t


def poly_sdf(x, y, pts):
    """多边形有向距离（里面为正）。"""
    d = np.full(x.shape, 9.0)
    inside = np.zeros(x.shape, bool)
    n = len(pts)
    for i in range(n):
        ax, ay = pts[i]
        bx, by = pts[(i + 1) % n]
        d = np.minimum(d, seg_dist(x, y, ax, ay, bx, by)[0])
        cross = (ay > y) != (by > y)
        inside ^= cross & (x < (bx - ax) * (y - ay) / ((by - ay) if by != ay else 1e-9) + ax)
    return np.where(inside, d, -d)


def over(base, lum, a):
    """把一层（亮度、透明度）盖到底图上。"""
    L, A = base
    na = a + A * (1 - a)
    return np.where(na > 1e-6, (lum * a + L * A * (1 - a)) / np.maximum(na, 1e-6), lum), na


# ---------------------------------------------------------------- 粒子格子：每个函数画一帧，t 是 0..1 的进度，返回 (亮度, 透明度)
def flame(x, y, t, i, p, seed):
    """一簇往上舔的火苗：根部宽、尖端分叉，后半段从下往上被吃掉。"""
    N = Noise(seed)
    s = mix(0.75, 1.0, sstep(0, 0.25, t))
    x, y = x / s, (y + 0.12) / s
    h = (y + 0.85) / 1.65
    sway = (N.fbm(y * 1.3 - t * 2.4, np.full_like(y, 3.7), 2) - 0.5) * 1.1 * np.clip(h, 0, 1.2)
    lick = (N.fbm(x * 2.6 + 5, y * 1.5 - t * 3.0, 4) - 0.5)
    w = 0.62 * np.power(np.clip(h, 0, 1), 0.45) * np.power(np.clip(1.05 - h, 0, 1), 0.85) * 1.55
    f = w - np.abs(x + sway) + lick * p.get("lick", 0.75) * np.clip(h, 0.1, 1)
    f = f - sstep(0.4, 1.12, t) * (0.62 - 0.30 * h + 0.5 * lick)
    f = np.where((h > 0) & (h < 1.1), f, -1)
    a = sstep(0.0, p.get("edge", 0.10), f)
    lum = 0.5 + 0.28 * sstep(0.10, 0.17, f) + 0.22 * sstep(0.27, 0.36, f)
    return lum, a


def burst(x, y, t, i, p, seed):
    """命中爆开：从中心射出的尖刺，中间很快空出来（不挡住拳脚）。style: needle 细针 / lick 火舌 / petal 水瓣 / crystal 冰棱 / dust 尘。"""
    r = np.random.default_rng(seed)
    N = Noise(seed + 1)
    style = p.get("style", "needle")
    n = p.get("spikes", 14)
    rr, th = np.hypot(x, y), np.arctan2(y, x)
    grow = 1 - (1 - t) ** 3
    ro0 = mix(0.66, 0.92, grow)
    ri = mix(p.get("hole", 0.10), 0.80, t ** 1.15)
    if style in ("lick", "dust"):
        th = th + (N.fbm(x * 2 + 4, y * 2 - t, 3) - 0.5) * (1.3 if style == "lick" else 0.8)
    f = np.full(x.shape, -1.0)
    for k in range(n):
        a0 = TAU * (k + r.uniform(-0.38, 0.38)) / n
        L = ro0 * (r.uniform(0.88, 1.0) if k % 3 == 0 else r.uniform(0.45, 0.8))
        w = {"needle": 0.05, "lick": 0.17, "petal": 0.13, "crystal": 0.10, "dust": 0.24}[style] * (r.uniform(1.0, 1.35) if k % 3 == 0 else r.uniform(0.6, 1.0))
        d = np.abs((th - a0 + math.pi) % TAU - math.pi)
        side = rr * np.sin(np.minimum(d, 1.5))
        q = (rr - ri * r.uniform(0.75, 1.0)) / max(L - ri * 0.9, 0.04)
        if style == "crystal":
            prof = np.minimum(q * 5, (1 - q) * 1.4)
        elif style == "petal":
            prof = np.where(q < 0.8, 0.35 + 0.65 * np.clip(q / 0.8, 0, 1), np.sqrt(np.clip(1 - ((q - 0.8) / 0.2) ** 2, 0, 1)))
            prof = np.minimum(prof, q * 8)
        else:
            prof = np.minimum(q * 7, np.power(np.clip(1 - q, 0, 1), 0.8))
        fk = np.where((q > 0) & (q < 1) & (d < 1.5), w * np.clip(prof, 0, 1) - side, -1.0)
        f = np.maximum(f, fk)
    if style in ("lick", "dust"):
        f = f - (N.fbm(x * 5, y * 5 - t * 2, 3) - 0.35) * 0.12 * (0.4 + t)
    f = f - 0.05 * sstep(0.6, 1, t) * (1.6 if style != "needle" else 0.7)
    e = {"needle": 0.02, "lick": 0.03, "petal": 0.02, "crystal": 0.012, "dust": 0.09}[style]
    a = sstep(0, e, f)
    lum = 0.62 + 0.38 * sstep(e * 1.2, e * 3.2, f)
    if style == "crystal":  # 冰棱中脊一亮一暗两个面
        lum = np.where(np.sin(th * n) > 0, 1.0, 0.68)
    if t < 0.12:  # 只有最开始有一个小的亮心
        c = np.exp(-(rr / 0.20) ** 2)
        lum, a = np.maximum(lum, c), np.maximum(a, c)
    return lum, a


def ring(x, y, t, i, p, seed):
    """冲击环：外沿清楚，内侧拖着往外甩的丝；越往后越薄、断成几截。"""
    N = Noise(seed)
    rr, th = np.hypot(x, y), np.arctan2(y, x)
    k = int(p.get("teeth", 9))
    u = (th / TAU + 0.5) * k
    n1 = N.fbm(u, rr * 1.5 + t * 0.6, 3, px=k)
    fine = N.fbm(u * 4, rr * 2 + 9, 2, px=k * 4)
    R = 0.84 + (n1 - 0.5) * p.get("rough", 0.08)
    inner = mix(0.42, 0.07, sstep(0, 0.85, t))
    d = R - rr
    edge = sstep(0, 0.02, d)
    tail = np.clip(1 - d / (inner * (0.35 + 1.3 * fine)), 0, 1)
    a = edge * np.power(tail, 1.3)
    a = a * sstep(sstep(0.4, 1.1, t) * 0.66 - 0.12, sstep(0.4, 1.1, t) * 0.66 + 0.06, n1)
    return 0.6 + 0.4 * sstep(0.45, 0.85, tail), a


def _bolt_path(r, a, b, jag, depth=5):
    pts = [np.array(a, float), np.array(b, float)]
    amp = jag
    for _ in range(depth):
        out = [pts[0]]
        for q0, q1 in zip(pts, pts[1:]):
            d = q1 - q0
            m = (q0 + q1) / 2 + np.array([-d[1], d[0]]) * r.uniform(-amp, amp)
            out += [m, q1]
        pts = out
    return pts


def bolt(x, y, t, i, p, seed):
    """闪电：每格一条不同走向的折线，带分叉。随机播放就是噼啪跳动。"""
    r = np.random.default_rng(seed * 100 + i)
    ang = r.uniform(-0.35, 0.35)
    c, s = math.cos(ang), math.sin(ang)
    x, y = x * c - y * s, x * s + y * c
    main = _bolt_path(r, (r.uniform(-0.15, 0.15), -0.86), (r.uniform(-0.15, 0.15), 0.86), 0.34)
    lum, a = np.full(x.shape, 0.6), np.zeros(x.shape)

    def draw(path, w):
        nonlocal lum, a
        n = len(path) - 1
        for k in range(n):
            d, q = seg_dist(x, y, *path[k], *path[k + 1])
            pos = (k + q) / n
            ww = w * np.sin(np.clip(pos * 0.94 + 0.05, 0, 1) * math.pi) ** 0.5
            core = sstep(ww, ww * 0.45, d)
            glow = 0.38 * np.exp(-(d / (ww * 3.2 + 1e-4)) ** 2)
            lum = np.maximum(lum, 0.6 + 0.4 * core)
            a = np.maximum(a, np.maximum(core, glow))

    draw(main, p.get("width", 0.040))
    for _ in range(p.get("branches", 3)):
        k = int(r.integers(6, len(main) - 8))
        q = main[k]
        side = r.choice([-1, 1])
        draw(_bolt_path(r, q, q + np.array([side * r.uniform(0.25, 0.5), r.uniform(0.15, 0.45)]), 0.36, 4), p.get("width", 0.04) * 0.55)
    return lum, a


def shard(x, y, t, i, p, seed):
    """晶体碎片：长条多边形，左右两个切面一亮一暗，尖头。"""
    r = np.random.default_rng(seed * 100 + i)
    L, W = r.uniform(0.7, 0.88), r.uniform(0.2, 0.36)
    k0, k1 = r.uniform(0.1, 0.45), r.uniform(-0.5, -0.15)
    top, bot = (r.uniform(-0.08, 0.08), L), (r.uniform(-0.1, 0.1), -L * r.uniform(0.75, 1))
    rt, lt, rb, lb = (W, k0), (-W * r.uniform(0.6, 1), k0 * 0.6), (W * r.uniform(0.6, 1), k1), (-W, k1 * 0.7)
    f = poly_sdf(x, y, [top, rt, rb, bot, lb, lt])
    a = sstep(0, 0.02, f)
    ridge = np.interp(y, [bot[1], k1, k0, top[1]], [bot[0], 0.05 * W, -0.15 * W, top[0]])
    lum = np.where(x > ridge, 0.62, 0.9)
    lum = np.where(y > np.interp(x, [-W, 0, W], [k0 * 0.6, k0 * 0.8, k0]), np.minimum(lum + 0.12, 1), lum)
    line = np.exp(-(np.minimum(np.abs(x - ridge), np.maximum(f, 0)) / 0.022) ** 2)
    return np.maximum(lum, line), a * mix(0.82, 1, line)


def rock(x, y, t, i, p, seed):
    """碎石块：不规则多边形，三种明暗的切面。"""
    r = np.random.default_rng(seed * 100 + i)
    n = int(r.integers(5, 8))
    angs = np.sort((np.arange(n) + r.uniform(-0.3, 0.3, n)) / n * TAU)
    rad = r.uniform(0.6, 0.88, n)
    pts = [(rad[k] * math.cos(angs[k]), rad[k] * math.sin(angs[k])) for k in range(n)]
    c = r.uniform(-0.2, 0.2, 2)
    a = sstep(0, 0.025, poly_sdf(x, y, pts))
    lum = np.full(x.shape, 0.6)
    for k in range(n):
        q0, q1 = pts[k], pts[(k + 1) % n]
        nx, ny = (q0[0] + q1[0]) / 2 - c[0], (q0[1] + q1[1]) / 2 - c[1]
        shade = 0.62 + 0.34 * (nx * -0.45 + ny * 0.89) / (math.hypot(nx, ny) + 1e-6)
        lum = np.where(poly_sdf(x, y, [tuple(c), q0, q1]) > 0, shade, lum)
    grain = Noise(seed + i).fbm(x * 6, y * 6, 3)
    return np.clip(lum + (grain - 0.5) * 0.25, 0, 1), a


def splash(x, y, t, i, p, seed):
    """水花：一圈往外飞的水舌和水珠，边缘亮、中间透。"""
    r = np.random.default_rng(seed)
    grow = 1 - (1 - t) ** 2.2
    field = np.zeros(x.shape)
    for k in range(p.get("drops", 13)):
        a0 = TAU * (k + r.uniform(-0.4, 0.4)) / p.get("drops", 13)
        R = r.uniform(0.45, 0.82) * mix(0.35, 1.0, grow)
        for m in range(4):  # 从根到头一串圆，头大根细，后期断开
            q = m / 3
            rad = mix(0.05, r.uniform(0.09, 0.15), q) * mix(1.15, 0.6, t) * (1 if q == 1 else np.clip(1.25 - 1.5 * t, 0, 1))
            cx, cy = math.cos(a0) * R * mix(0.55, 1, q), math.sin(a0) * R * mix(0.55, 1, q) - 0.12 * t * t
            field += np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (rad * rad + 1e-5)) * (rad > 0.004)
    rr = np.hypot(x, y)
    field += 1.0 * np.exp(-((rr - 0.32 * mix(0.5, 1.2, grow)) / (0.12 * (1 - t) + 0.01)) ** 2) * (1 - sstep(0.25, 0.6, t))
    f = field - 0.5
    a = sstep(0, 0.12, f)
    rim = sstep(0.55, 0.12, f)
    spec = Noise(seed + 3).fbm(x * 4, y * 4, 2)
    lum = 0.55 + 0.45 * np.maximum(rim, sstep(0.58, 0.66, spec))
    return lum, a * mix(0.62, 1.0, rim) * (1 - 0.6 * sstep(0.8, 1, t))


def smoke(x, y, t, i, p, seed):
    """一团翻滚的烟：几个球并起来，上亮下暗，后期从边上被吃空。"""
    r = np.random.default_rng(seed)
    N = Noise(seed + 2)
    s = mix(0.62, 0.95, 1 - (1 - t) ** 2)
    wx = (N.fbm(x * 1.8 + 3, y * 1.8 - t * 0.9, 3) - 0.5) * 0.45
    wy = (N.fbm(x * 1.8 + 40, y * 1.8 - t * 0.9, 3) - 0.5) * 0.45
    X, Y = (x + wx) / s, (y + wy) / s
    f, sh = np.full(x.shape, -1.0), np.zeros(x.shape)
    for k in range(8):
        a0, R = TAU * k / 7 + r.uniform(-0.3, 0.3), (0 if k == 7 else r.uniform(0.3, 0.45))
        cx, cy, rad = R * math.cos(a0), R * math.sin(a0), r.uniform(0.27, 0.42)
        d = rad - np.hypot(X - cx, Y - cy)
        sh = np.where(d > f, ((Y - cy) * 0.8 - (X - cx) * 0.4) / rad, sh)
        f = np.maximum(f, d)
    n = N.fbm(x * 3 + 7, y * 3 - t * 1.2, 4)
    f = f - (n - 0.4) * 0.30 - sstep(0.25, 1.15, t) * mix(0.02, 0.62, n)
    a = sstep(0, p.get("edge", 0.16), f)
    lum = np.clip(0.72 + 0.2 * sh + (n - 0.5) * 0.35, 0.35, 1)
    return lum, a * p.get("opacity", 0.9)


def swirl(x, y, t, i, p, seed):
    """风：几道弯弯的细弧线绕着中心甩出去。"""
    r = np.random.default_rng(seed)
    rr, th = np.hypot(x, y), np.arctan2(y, x)
    lum, a = np.full(x.shape, 0.75), np.zeros(x.shape)
    for k in range(p.get("lines", 7)):
        R = mix(0.25, 0.84, (k + r.uniform(0, 0.7)) / p.get("lines", 7)) * mix(0.8, 1.02, t)
        a0, span = r.uniform(0, TAU) + t * mix(3.2, 1.6, R), r.uniform(1.3, 2.6) * mix(1, 0.55, t)
        q = ((th - a0) % TAU) / span
        w = 0.05 * r.uniform(0.6, 1.3) * np.sin(np.clip(q, 0, 1) ** 1.6 * math.pi) * mix(1, 0.35, t)
        f = np.where(q < 1, w - np.abs(rr - R * (1 - 0.13 * (1 - q))), -1)
        ak = sstep(0, 0.018, f)
        lum = np.where(ak > a, 0.7 + 0.3 * sstep(0.01, 0.035, f), lum)
        a = np.maximum(a, ak)
    return lum, a


def glint(x, y, t, i, p, seed):
    """星芒：四条细长的光 + 小亮心。"""
    rr = np.hypot(x, y)
    k = p.get("thin", 0.045)
    ray = np.maximum(np.exp(-np.abs(y) / (k * np.clip(1 - np.abs(x) / 0.9, 0.001, 1))), np.exp(-np.abs(x) / (k * np.clip(1 - np.abs(y) / 0.9, 0.001, 1))))
    a = np.clip(ray * np.clip(1 - rr / 0.9, 0, 1) + np.exp(-(rr / 0.15) ** 2), 0, 1)
    return 0.7 + 0.3 * sstep(0.4, 0.8, a), a


def needle(x, y, t, i, p, seed):
    """火花：一根两头尖的亮线（沿速度方向，竖直）。"""
    w = 0.15 * np.power(np.clip(1 - np.abs(y) / 0.9, 0, 1), 0.7) + 1e-4
    q = np.abs(x) / w
    core = sstep(1.0, 0.3, q)
    return 0.65 + 0.35 * core, np.maximum(core, 0.4 * np.exp(-(q / 1.8) ** 2)) * (np.abs(y) < 0.9)


def shape(x, y, t, i, p, seed):
    """自由画：agent 直接写轮廓点，用来画花瓣、羽毛、符文、心形这类库里没有的东西。
    layers: [{"points": [[x,y],...], "closed": true, "width": 线宽（不闭合时用）, "repeat": 绕中心转几份, "mirror": 左右对称,
              "lum": 亮度, "glow": 外发光宽度, "alpha": 透明度}]，坐标 [-1,1]。
    smooth: 把点连成曲线（默认 true）。anim: {"scale": [起, 止], "spin": 转多少度, "erode": 0..1 后期被吃掉多少}"""
    an = p.get("anim", {})
    s0, s1 = an.get("scale", [1, 1])
    s, ang = mix(s0, s1, 1 - (1 - t) ** 2), math.radians(an.get("spin", 0)) * t
    c, sn = math.cos(ang) / s, math.sin(ang) / s
    x, y = x * c + y * sn, -x * sn + y * c
    base = (np.full(x.shape, 0.7), np.zeros(x.shape))
    for ly in p["layers"]:
        pts = [tuple(q) for q in ly["points"]]
        closed = ly.get("closed", True)
        if ly.get("smooth", p.get("smooth", True)) and len(pts) > 2:
            pts = catmull(pts, closed, 6)
        n = ly.get("repeat", 1)
        f = np.full(x.shape, -9.0)
        for k in range(n):
            a0 = TAU * k / n
            X, Y = x * math.cos(a0) + y * math.sin(a0), -x * math.sin(a0) + y * math.cos(a0)
            for m in ((1, -1) if ly.get("mirror") else (1,)):
                if closed:
                    fk = poly_sdf(X * m, Y, pts)
                else:
                    fk = ly.get("width", 0.05) - np.min([seg_dist(X * m, Y, *u, *v)[0] for u, v in zip(pts, pts[1:])], 0)
                f = np.maximum(f, fk)
        if an.get("erode"):
            f = f - (Noise(seed).fbm(x * 3, y * 3, 3) * 0.5) * an["erode"] * sstep(0.35, 1, t)
        a = np.maximum(sstep(0, 0.02, f), 0.45 * np.exp(-(np.minimum(f, 0) / ly["glow"]) ** 2) if ly.get("glow") else 0)
        base = over(base, ly.get("lum", 1.0), a * ly.get("alpha", 1.0))
    return base


def catmull(pts, closed, k):
    n = len(pts)
    out = []
    for i in range(n if closed else n - 1):
        g = (lambda j: pts[j % n]) if closed else (lambda j: pts[min(max(j, 0), n - 1)])
        p0, p1, p2, p3 = (np.array(g(i + d), float) for d in (-1, 0, 1, 2))
        for s in range(k):
            u = s / k
            out.append(tuple(0.5 * (2 * p1 + (p2 - p0) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (3 * p1 - p0 - 3 * p2 + p3) * u ** 3)))
    return out if closed else out + [tuple(pts[-1])]


CELLS = {f.__name__: f for f in (flame, burst, ring, bolt, shard, rock, splash, smoke, swirl, glint, needle, shape)}


# ---------------------------------------------------------------- 拖尾：u 横跨 [-1,1]，v 沿长度 0（尾）..1（手）
def trail(u, v, p, seed):
    """style: plain 干净的刀光 / fire 火舌 / water 水流 / lightning 电弧 / ice 冰棱 / earth 尘土碎石 / air 风丝"""
    N = Noise(seed)
    style = p.get("style", "plain")
    # 总体轮廓：手这端很快收尖，往后宽、尾巴拉细；亮芯靠手这端更亮
    env = np.power(sstep(0, 0.75, v), 0.8) * mix(1, 0.55, sstep(0.86, 1.0, v)) * 0.86
    tail = 1 - v
    au = np.abs(u)
    fib = N.fbm(u * 5, v * 1.6, 3)            # 沿长度拉长的丝
    lum, a = np.zeros(u.shape) + 0.7, np.zeros(u.shape)
    if style == "fire":
        wob = (N.fbm(u * 1.5 + 9, v * 4.0, 3) - 0.5) * 0.5 * (0.25 + tail)
        lick = N.fbm(u * 2.5, v * 6 + au * 2.5, 4) - 0.5
        f = env - np.abs(u + wob) + lick * (0.35 + 1.1 * tail)
        f = f - tail * 0.35
        a = sstep(0, 0.10, f)
        lum = 0.5 + 0.28 * sstep(0.16, 0.24, f) + 0.22 * sstep(0.42, 0.52, f)
    elif style == "water":
        wave = 0.16 * np.sin(v * 9 + 1) * tail + (N.fbm(v * 3, u * 0 + 5, 2) - 0.5) * 0.3
        f = env * (0.9 + 0.2 * np.sin(v * 15)) - np.abs(u + wave)
        body = sstep(0, 0.05, f)
        rim = np.exp(-((f - 0.05) / 0.05) ** 2)
        flow = N.fbm((u + wave) * 4, v * 1.8 + 3, 3)
        streak = sstep(0.55, 0.62, flow)
        a = body * mix(0.42, 1.0, np.maximum(rim, streak)) * sstep(0, 0.3, v)
        lum = 0.5 + 0.5 * np.maximum(rim, streak)
        r = np.random.default_rng(seed)
        for _ in range(16):  # 甩出去的水珠
            cu, cv, rad = r.uniform(-0.85, 0.85), r.uniform(0.05, 0.7), r.uniform(0.025, 0.06)
            d = np.hypot(u - cu, (v - cv) * p.get("aspect", 4))
            k = sstep(rad * 1.3, rad, d)
            a, lum = np.maximum(a, k), np.where(k > 0.3, 0.95, lum)
    elif style == "lightning":
        r = np.random.default_rng(seed)
        asp = p.get("aspect", 4)
        for k in range(6):
            kn = np.linspace(0.02, 0.99, 7 if k == 0 else 9)  # 先定几个左右错开的拐点，再逐段细分
            amp = (0.22 if k == 0 else 0.72) * np.sin(np.linspace(0.35, 0.93, len(kn)) * math.pi) ** 0.7
            xs = r.uniform(-1, 1, len(kn)) * amp
            path = []
            for j in range(len(kn) - 1):
                path += _bolt_path(r, (xs[j], kn[j] * asp), (xs[j + 1], kn[j + 1] * asp), 0.22, 3)[:-1]
            path = [(q[0], q[1] / asp) for q in path]
            w = 0.12 if k == 0 else 0.045
            for q0, q1 in zip(path, path[1:]):
                d, _ = seg_dist(u, v * asp, q0[0], q0[1] * asp, q1[0], q1[1] * asp)
                ww = w * (0.35 + 0.65 * q0[1])
                core = sstep(ww, ww * 0.4, d)
                a = np.maximum(a, np.maximum(core, 0.45 * np.exp(-(d / (ww * 3)) ** 2)))
                lum = np.maximum(lum, 0.6 + 0.4 * core)
        a = a * sstep(0.0, 0.3, v)
        haze = 0.32 * sstep(0, 0.6, env - au) * fib
        a = np.maximum(a, haze)
    elif style == "ice":
        r = np.random.default_rng(seed)
        f = env * 0.42 - au
        a, lum = sstep(0, 0.03, f) * 0.9, np.where(u > 0, 0.7, 0.95)
        for k in range(26):  # 两侧斜着长出来的冰棱
            v0, sd = r.uniform(0.08, 0.93), r.choice([-1, 1])
            L, w = r.uniform(0.35, 0.85) * np.interp(v0, [0, 0.7, 1], [0.35, 1, 0.5]), r.uniform(0.012, 0.03)
            q = (u * sd) / L
            mid = v0 - q * 0.10
            fk = np.where((q > 0) & (q < 1), w * (1 - q) - np.abs(v - mid), -1)
            ak = sstep(0, 0.002, fk)
            lum = np.where(ak > 0.5, np.where(v > mid, 1.0, 0.66), lum)
            a = np.maximum(a, ak * 0.92)
    elif style == "earth":
        n = N.fbm(u * 3, v * 9, 4)
        f = env * 1.1 - au - (n - 0.45) * (0.5 + 0.7 * tail)
        a = sstep(0, 0.30, f) * 0.85
        lum = 0.55 + 0.5 * (n - 0.3)
        r = np.random.default_rng(seed)
        for k in range(22):
            cu, cv, rad = r.uniform(-0.8, 0.8), r.uniform(0.1, 0.95), r.uniform(0.05, 0.13)
            m = int(r.integers(4, 7))
            pts = [(cu + rad * r.uniform(0.7, 1.2) * math.cos(TAU * j / m + k), (cv * 4 + rad * r.uniform(0.7, 1.2) * math.sin(TAU * j / m + k))) for j in range(m)]
            ak = sstep(0, 0.01, poly_sdf(u, v * 4, pts))
            lum = np.where(ak > 0.5, np.where(u > cu, 0.62, 0.95), lum)
            a = np.maximum(a, ak)
    elif style == "air":
        r = np.random.default_rng(seed)
        for k in range(11):
            c0, L0, L1 = r.uniform(-0.75, 0.75), r.uniform(0.0, 0.45), r.uniform(0.7, 1.0)
            q = (v - L0) / (L1 - L0)
            mid = c0 * np.interp(v, [0, 0.8, 1], [1.0, 0.8, 0.35]) + 0.05 * np.sin(v * 6 + k)
            w = r.uniform(0.025, 0.07) * np.where((q > 0) & (q < 1), np.sin(np.clip(q, 0, 1) ** 1.5 * math.pi), 0)
            ak = sstep(0, 0.02, w - np.abs(u - mid)) * r.uniform(0.6, 1)
            a, lum = np.maximum(a, ak), np.maximum(lum, 0.7 + 0.3 * ak)
        a = np.maximum(a, 0.18 * sstep(0, 0.5, env - au) * fib)
    else:  # plain：亮芯 + 两侧拉丝
        core = sstep(0, 0.12, env * 0.34 - au)
        side = sstep(0, 0.55, env - au) * sstep(0.28 + 0.22 * tail, 0.55 + 0.2 * tail, fib)
        a = np.maximum(core, side * 0.85)
        lum = 0.6 + 0.4 * np.maximum(core, side * 0.4)
    return lum, a * sstep(1.0, 0.93, au) * sstep(0, 0.02, v) * sstep(1.0, 0.985, v)


# ---------------------------------------------------------------- 出图
def _down(img, k):
    h, w = img.shape
    return img.reshape(h // k, k, w // k, k).mean((1, 3))


def paint(spec: dict, ss: int = 2) -> np.ndarray:
    """按规格画出整张贴图，返回 H×W×4 的 uint8（行 0 在最上面）。"""
    p, seed = spec.get("params", {}), int(spec.get("seed", 1))
    if spec["kind"] == "trail":
        w, h = spec.get("size", [256, 1024])
        W, H = w * ss, h * ss
        u = (np.arange(W) + 0.5) / W * 2 - 1
        v = (np.arange(H) + 0.5) / H
        u, v = np.meshgrid(u, v)
        lum, a = trail(u, v, p, seed)
        lum, a = np.broadcast_to(lum, u.shape), np.broadcast_to(a, u.shape)
        la, a = _down(lum * a, ss), _down(a, ss)
        plain = _down(lum, ss)
        lum = np.where(a > 1e-3, la / np.maximum(a, 1e-3), plain)
    else:
        size, g = spec.get("size", 1024), spec.get("grid", 1)
        S = size // g * ss
        ax = (np.arange(S) + 0.5) / S * 2 - 1
        x, y = np.meshgrid(ax, -ax)
        fn = CELLS[spec["kind"]]
        n = g * g
        lum, a = np.zeros((size, size)), np.zeros((size, size))
        guard = sstep(0.985, 0.92, np.maximum(np.abs(x), np.abs(y)))
        for i in range(n):
            L, A = fn(x, y, i / max(n - 1, 1) if n > 1 else p.get("t", 0.0), i, p, seed)
            A = np.clip(A, 0, 1) * guard
            la, da = _down(np.broadcast_to(L, x.shape) * A, ss), _down(A, ss)
            r, c, s = i // g, i % g, S // ss
            sl = (slice(r * s, r * s + s), slice(c * s, c * s + s))
            a[sl] = da
            lum[sl] = np.where(da > 1e-3, la / np.maximum(da, 1e-3), 0.8)
    out = np.empty((*lum.shape, 4), np.uint8)
    out[..., :3] = (np.clip(lum, 0, 1) * 255 + 0.5).astype(np.uint8)[..., None]
    out[..., 3] = (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
    return out


def write_png(path: Path, rgba: np.ndarray) -> None:
    h, w, _ = rgba.shape
    rows = np.empty((h, w * 4 + 1), np.uint8)
    rows[:, 0] = 1  # Sub 滤波，比不滤小得多
    flat = rgba.reshape(h, w * 4)
    rows[:, 1:5] = flat[:, :4]
    rows[:, 5:] = flat[:, 4:] - flat[:, :-4]

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows.tobytes(), 9)) + chunk(b"IEND", b""))


def stats(rgba: np.ndarray, spec: dict) -> dict:
    """自动体检：太空、太满、贴到格子边、第一帧是空的，都算画坏了。"""
    a = rgba[..., 3].astype(float) / 255
    res = {"coverage": round(float(a.mean()), 3), "problems": []}
    if spec["kind"] == "trail":
        if a[:, [0, -1]].max() > 0.05:
            res["problems"].append("左右边没有收干净，拖尾边缘会有硬线")
        cells = [a]
    else:
        g = spec.get("grid", 1)
        s = a.shape[0] // g
        cells = [a[r * s:r * s + s, c * s:c * s + s] for r in range(g) for c in range(g)]
        # 形状在格子里实际占多大：运行时按它把粒子放大，画面尺寸才等于写的尺寸
        ys, xs = np.nonzero(np.max(cells, 0) > 0.25)
        ext = max(np.abs(ys - s / 2).max(), np.abs(xs - s / 2).max()) / (s / 2) if len(ys) else 1
        res["scale"] = round(float(min(2.0, 1 / max(ext, 0.1))), 2)
        if max(max(c[0].max(), c[-1].max(), c[:, 0].max(), c[:, -1].max()) for c in cells) > 0.02:
            res["problems"].append("画到了格子边上，会串到邻格")
        if cells[0].mean() < 0.01:
            res["problems"].append("第 1 帧几乎是空的（低内存设备只显示静态图）")
    if a.mean() < 0.01:
        res["problems"].append("几乎是空的")
    if a.mean() > 0.6:
        res["problems"].append("太满，会糊成一块")
    if len(cells) > 4 and max(float(np.abs(cells[0] - c).mean()) for c in cells[1:]) < 0.005:
        res["problems"].append("各帧几乎一样，没必要用序列帧")
    return res
