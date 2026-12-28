"""离线特效预览的画图部分：把 FxDriver.luau 交出的快照画成和 Studio 编辑模式差不多的图。只用 numpy。

  <装了 numpy 的 Python> scripts/fx_render.py -- <job.json>        （或 blender -b -P scripts/fx_render.py -- <job.json>）
job：{"scene": 快照文件（每行一段 JSON）, "size": [宽, 高], "fov_deg", "ground", "body": {"sizes", "shapes", "block"},
      "poses": {帧: {部件: 12 个数}}, "views": {机位: {"eye", "look"}}, "shots": [{"line": 第几行, "out": png}]}
准的：位置、大小、朝向、先后遮挡、颜色叠加。近似的：粒子贴图（程序画的替身，不含 Roblox 素材）、材质、光照、泛光；人物没有脸和衣服细节。
地面、天空、影子、灯和亮度的数值按 Studio 截图量出来的（2026-12-27，9 个动作的旧截图）。
"""
import json
import math
import struct
import sys
import zlib

import numpy as np

F = np.float32
SUN = np.array([-0.73, 1.0, -0.52], F)  # 指向太阳
SUN /= np.linalg.norm(SUN)
SKY = np.array([[-90, 174, 206, 217], [0, 184, 210, 219], [3, 166, 204, 218], [6, 147, 198, 219], [9, 131, 192, 219], [12, 115, 185, 218], [15, 101, 176, 218],
                [18, 86, 167, 217], [21, 71, 155, 216], [24, 59, 143, 215], [27, 48, 133, 214], [90, 30, 100, 200]], F)
AMBIENT, SUNLIGHT = np.array([0.40, 0.46, 0.62], F), np.array([0.62, 0.60, 0.55], F)
EMISSIVE = {"Neon"}
# Neon 在 Studio 里的显示颜色：写的值 → 看到的值（0–255，逐通道，从截图里量的）。暗的更暗，亮的更亮
NEON = np.array([[0, 0], [20, 1], [37, 5], [50, 15], [66, 45], [75, 62], [95, 105], [140, 190], [185, 248], [255, 255]], F)
SEE_THROUGH = {"Glass": 0.75, "ForceField": 0.5}


def lin(c):
    c = np.asarray(c, F)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(F)


def srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def unit(v):
    v = np.asarray(v, F)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-6)


# ---------------------------------------------------------------- 三角形 → 像素
class Camera:
    def __init__(self, eye, look, fov, size):
        self.eye = np.array(eye, F)
        self.w, self.h = size
        self.f = unit(np.array(look, F) - self.eye)
        self.r = unit(np.cross(self.f, [0, 1, 0]))
        self.u = np.cross(self.r, self.f)
        self.s = 0.5 * self.h / math.tan(math.radians(fov) / 2)

    def project(self, p):
        d = p - self.eye
        z = d @ self.f
        s = self.s / np.maximum(z, 1e-3)
        return np.stack([self.w / 2 + (d @ self.r) * s, self.h / 2 - (d @ self.u) * s, z], -1)


def expand(lo, hi):
    """每行一段 [lo, hi] 整数区间 → (第几行, 整数)。"""
    n = np.maximum(hi - lo + 1, 0)
    idx = np.repeat(np.arange(len(n)), n)
    start = np.cumsum(n) - n
    return idx, np.arange(len(idx)) - start[idx] + lo[idx]


def raster(cam, tris):
    """tris [n,3,3] 世界坐标 → 每个像素：第几个三角形、像素编号、按透视校正的重心坐标、深度。碰到镜头平面的三角形不画。"""
    q = cam.project(tris)
    x, y, z = q[..., 0].astype(np.float64), q[..., 1].astype(np.float64), q[..., 2]
    area = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
    good = np.flatnonzero((z.min(1) > 0.1) & (np.abs(area) > 1e-9) & (x.max(1) > 0) & (x.min(1) < cam.w) & (y.max(1) > 0) & (y.min(1) < cam.h))
    x, y, z, area = x[good], y[good], z[good], area[good]
    t, row = expand(np.maximum(np.ceil(y.min(1) - 0.5), 0).astype(int), np.minimum(np.floor(y.max(1) - 0.5), cam.h - 1).astype(int))
    yy = row + 0.5
    lo, hi = np.zeros(len(t)), np.full(len(t), float(cam.w))
    sign = np.sign(area)[t]
    edges = []
    for i, j in ((1, 2), (2, 0), (0, 1)):  # 顶点 0、1、2 对面的边
        a = -(y[:, j] - y[:, i])[t] * sign
        c = ((x[:, j] - x[:, i])[t] * (yy - y[t, i]) + (y[:, j] - y[:, i])[t] * x[t, i]) * sign  # a*x + c >= 0 在里面
        edges.append((a, c))
        with np.errstate(divide="ignore", invalid="ignore"):
            at = -c / a
        lo = np.where(a > 1e-12, np.maximum(lo, at), lo)
        hi = np.where(a < -1e-12, np.minimum(hi, at), hi)
        hi = np.where((np.abs(a) <= 1e-12) & (c < 0), -1, hi)
    k, col = expand(np.ceil(lo - 0.5).astype(int), np.minimum(np.ceil(hi - 0.5) - 1, cam.w - 1).astype(int))
    t2 = t[k]
    b = np.stack([(a[k] * (col + 0.5) + c[k]) for a, c in edges], -1) / np.abs(area)[t2, None] / z[t2]
    inv = b.sum(1)
    return good[t2], row[k] * cam.w + col, (b / inv[:, None]).astype(F), (1 / inv).astype(F)


# ---------------------------------------------------------------- 形状
CUBE = np.array([[x, y, z] for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)], F)


def hull(quads, v):
    return np.concatenate([v[[q[0], q[1], q[2], q[0], q[2], q[3]]] for q in quads]).reshape(-1, 3, 3) if quads else np.zeros((0, 3, 3), F)


BOX = hull([(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], CUBE)
_W = np.array([[-.5, -.5, -.5], [.5, -.5, -.5], [-.5, -.5, .5], [.5, -.5, .5], [-.5, .5, .5], [.5, .5, .5]], F)
WEDGE = np.concatenate([hull([(0, 1, 3, 2), (2, 3, 5, 4), (0, 4, 5, 1)], _W), _W[[[0, 2, 4], [1, 5, 3]]]])


def _grid(rows, around):
    v = np.concatenate(rows)
    q = [(r * around + k, r * around + (k + 1) % around, (r + 1) * around + (k + 1) % around, (r + 1) * around + k) for r in range(len(rows) - 1) for k in range(around)]
    return hull(q, v)


def _ring(y, r, n):
    a = np.arange(n) * 2 * math.pi / n
    return np.stack([np.cos(a) * r, np.full(n, y), np.sin(a) * r], -1).astype(F)


BALL = _grid([_ring(-0.5 * math.cos(math.pi * i / 10), max(0.5 * math.sin(math.pi * i / 10), 1e-4), 16) for i in range(11)], 16)
CYLINDER = _grid([_ring(-0.5, 1e-4, 24), _ring(-0.5, 0.5, 24), _ring(0.5, 0.5, 24), _ring(0.5, 1e-4, 24)], 24)[..., [1, 0, 2]]  # 圆柱的轴是 X
SHAPES = {"block": BOX, "wedge": WEDGE, "ball": BALL, "cylinder": CYLINDER}
SMOOTH = {"ball", "cylinder", "body"}


def outward(tris, center):
    """朝外的单位法线（形状都是凸的，不依赖顶点顺序）。"""
    n = unit(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]))
    return np.where(((tris.mean(1) - center) * n).sum(1, keepdims=True) < 0, -n, n)


def corner_normals(tris, n, smooth):
    if not smooth:
        return np.repeat(n[:, None], 3, 1)
    key = np.round(tris.reshape(-1, 3), 3)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    acc = np.zeros((inv.max() + 1, 3), F)
    np.add.at(acc, inv.ravel(), np.repeat(n, 3, 0))
    return unit(acc)[inv.ravel()].reshape(-1, 3, 3)


# ---------------------------------------------------------------- 粒子贴图的替身：128×128 的（亮度, 不透明度）
def noise(seed, n=128, octaves=(4, 8, 16, 32)):
    rng = np.random.default_rng(seed)
    out = np.zeros((n, n), F)
    for o in octaves:
        g = rng.random((o + 1, o + 1)).astype(F)
        p = np.linspace(0, o, n, endpoint=False)
        i, t = p.astype(int), (p % 1).astype(F)
        t = t * t * (3 - 2 * t)
        a = g[i][:, i] * (1 - t) + g[i][:, i + 1] * t
        b = g[i + 1][:, i] * (1 - t) + g[i + 1][:, i + 1] * t
        out += (a * (1 - t[:, None]) + b * t[:, None]) * (4 / o)
    return (out - out.min()) / (out.max() - out.min())


def textures():
    p = (np.arange(128) + 0.5) / 64 - 1
    X, Y = np.meshgrid(p, p)
    R, A = np.hypot(X, Y), np.arctan2(Y, X)
    one = np.ones_like(R)
    fall = lambda r, k=2: np.clip(1 - r, 0, 1) ** k  # noqa: E731
    n1, n2 = noise(1), noise(2, octaves=(3, 6, 12, 24))
    star = np.clip(fall(R, 3) * 1.6 + 0.05 * fall(R, 1) / (np.minimum(np.abs(X), np.abs(Y)) + 0.05), 0, 1)
    sparks = np.zeros_like(R)
    rng = np.random.default_rng(5)
    for _ in range(9):
        cx, cy = rng.uniform(-0.65, 0.65, 2)
        sparks = np.maximum(sparks, np.clip(1.15 - np.hypot(X - cx, Y - cy) / rng.uniform(0.07, 0.17), 0, 1))
    vein = np.clip(1 - np.abs(n1 - 0.5) * 7, 0, 1)  # 截图里的火是一片细碎的亮纹，不是一团实心的火苗
    flame = np.clip((0.22 + 0.78 * vein) * np.clip((1.1 - R) * 2 + (n2 - 0.5) * 1.5, 0, 1), 0, 1)
    puff = 0.55 * np.clip(1 - R ** 2, 0, 1) * (0.6 + 0.4 * n2)  # 比满格淡：截图里的烟薄而宽
    rays = np.clip(fall(R, 1.5) * (0.6 + 0.6 * np.abs(np.sin(A * 5 + np.sin(A * 3) * 2))) * 1.5, 0, 1)
    ring = 0.45 * np.exp(-((R - 0.8) / 0.07) ** 2) + 0.12 * np.exp(-((R - 0.62) / 0.16) ** 2)
    swirl = np.clip(np.sin(A * 3 + R * 9) * 0.5 + 0.5, 0, 1) * np.exp(-((R - 0.6) / 0.25) ** 2)
    t = {"sparkles_main": (one, star), "fire_sparks_main": (one, sparks), "fire_main": (0.3 + 0.3 * vein, 0.7 * flame), "smoke_main": (0.75 + 0.15 * n2, puff),
         "explosion01_core_main": (one, rays), "explosion01_shockwave_main": (one, np.clip(ring, 0, 1)), "forcefield_glow_main": (one, 0.5 * fall(R, 1.6)),
         "forcefield_vortex_main": (one, swirl), "SquareParticle": (one, one)}
    return {k: np.stack([a, np.where(R > 1, 0, b) if k != "SquareParticle" else b], -1).astype(F) for k, (a, b) in t.items()}


# ---------------------------------------------------------------- 一张图
def transform(shape, c, size):
    R = np.array(c[3:12], F).reshape(3, 3)
    return (shape * np.array(size, F)) @ R.T + np.array(c[:3], F)


BODY_COLORS = {"Head": (150, 160, 185), "Hand": (150, 160, 190), "LowerLeg": (150, 160, 190), "Foot": (60, 64, 62), "UpperLeg": (42, 42, 50),
               "LowerTorso": (42, 42, 50), "UpperTorso": (62, 60, 60), "UpperArm": (66, 62, 60), "LowerArm": (66, 62, 60)}


def limb(shape):
    """角色一个部件的外形（部件坐标系，单位 stud）。"""
    v, a = np.array(shape["verts"], F), shape["around"]
    rows = [v[i:i + a] for i in range(0, len(v), a)]
    t = _grid([np.repeat(rows[0].mean(0)[None], a, 0), *rows, np.repeat(rows[-1].mean(0)[None], a, 0)], a)
    return t[np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 1e-7]


def body_tris(job, pose):
    """[(三角形, 角上的法线, 颜色)]"""
    out = []
    for name, c in pose.items():
        size = job["body"]["sizes"].get(name)
        if name == "HumanoidRootPart" or not size:
            continue
        shape = job["body"]["shapes"].get(name)
        if shape:
            t = transform(limb(shape), c, [1, 1, 1])
        else:
            t = transform(BOX, c, size)
        if name == "Head" and shape:  # 头顶和后脑勺是头发
            q = (t.mean(1) - np.array(c[:3], F)) @ np.array(c[3:12], F).reshape(3, 3) / np.array(size, F)
            top = (q[:, 1] > 0.24) | ((q[:, 2] > 0.1) & (q[:, 1] > -0.15))
            hair = t[top]
            out.append((hair, corner_normals(hair, outward(hair, np.array(c[:3], F)), True), lin(np.array([112, 92, 80], F) / 255)))
            t = t[~top]
        color = (150, 155, 165) if not shape else next(v for k, v in BODY_COLORS.items() if name.endswith(k))
        n = outward(t, np.array(c[:3], F))
        out.append((t, corner_normals(t, n, bool(shape)), lin(np.array(color, F) / 255)))
        if name == "Head":  # 眼睛：一道深色，看得出脸朝哪
            s, R = np.array(size, F), np.array(c[3:12], F).reshape(3, 3)
            b = transform(BOX, [*(np.array(c[:3]) + R @ (np.array([0, 0.06, -0.44 if shape else -0.5], F) * s)), *c[3:12]], s * np.array([0.45, 0.08, 0.08], F))
            out.append((b, corner_normals(b, outward(b, b.mean((0, 1))), False), lin(np.array([25, 25, 30], F) / 255)))
    return out


def light_at(pos, n, lights):
    """点光源打在表面上的颜色（线性）。"""
    out = np.zeros(pos.shape, F)
    for L in lights:
        d = np.array(L[:3], F) - pos
        r = np.linalg.norm(d, axis=-1, keepdims=True)
        fall = np.clip(1 - (r / L[6]) ** 2, 0, 1) * 0.55  # 截图里地面上的光又宽又平
        out += lin(L[3:6]) * L[7] * fall * np.clip(0.35 + 0.65 * (d * n).sum(-1, keepdims=True) / np.maximum(r, 1e-3), 0, 1)
    return out


def blur(img, sigma):
    r = max(1, int(sigma * 2.5))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2).astype(F)
    k /= k.sum()
    for ax in (0, 1):
        pad = [(r, r) if i == ax else (0, 0) for i in range(img.ndim)]
        p = np.pad(img, pad, "edge")
        img = sum(w * np.take(p, np.arange(i, i + img.shape[ax]), ax) for i, w in enumerate(k))
    return img


def background(cam, ground, shadow_tris, lights):
    """天空和测试 place 的地板（4 stud 一格，1 stud 细线），带影子和点光源。返回线性颜色和深度。"""
    yy, xx = np.mgrid[0:cam.h, 0:cam.w].astype(F)
    d = cam.f + ((xx + 0.5 - cam.w / 2) / cam.s)[..., None] * cam.r - ((yy + 0.5 - cam.h / 2) / cam.s)[..., None] * cam.u
    el = np.degrees(np.arcsin(d[..., 1] / np.linalg.norm(d, axis=-1)))
    col = lin(np.stack([np.interp(el, SKY[:, 0], SKY[:, i]) for i in (1, 2, 3)], -1) / 255)
    z = np.full((cam.h, cam.w), 1e9, F)
    t = np.where(d[..., 1] < -1e-4, (ground - cam.eye[1]) / np.minimum(d[..., 1], -1e-4), 1e9)
    hit = t < 400
    p = cam.eye + d[hit] * t[hit][:, None]
    x, y = p[:, 0], p[:, 2]
    foot = np.maximum(t[hit] / cam.s * np.sqrt(t[hit] / max(cam.eye[1] - ground, 1)), 1e-4)  # 一个像素盖多少 stud，远处把线糊开

    def line(v, step, w):
        e = np.abs((v / step + 0.5) % 1 - 0.5) * step
        return np.clip((w / 2 + foot / 2 - e) / foot, 0, 1) * np.minimum(1, w / foot)

    check = ((np.floor(x / 4) + np.floor(y / 4)) % 2)[:, None]
    base = np.array([97, 109, 133], F) + check * np.array([11, 11, 11], F) * np.clip(1.5 - foot / 3, 0, 1)[:, None]
    thin = np.maximum(line(x, 1, 0.05), line(y, 1, 0.05))[:, None]
    bold = np.maximum(line(x, 4, 0.14), line(y, 4, 0.14))[:, None]
    base = base * (1 - 0.10 * thin) * (1 - 0.13 * bold)
    far = np.clip((t[hit] - 60) / 340, 0, 1)[:, None]
    floor = lin((base * (1 - far) + np.array([118, 134, 157], F) * far) / 255)
    if len(shadow_tris):  # 沿太阳方向投到地面，边缘糊一点
        k = (shadow_tris[..., 1:2] - ground) / SUN[1]
        flat = shadow_tris - SUN * k
        _, pix, _, _ = raster(cam, flat)
        m = np.zeros(cam.h * cam.w, F)
        m[pix] = 1
        m = blur(m.reshape(cam.h, cam.w), 6.0 * cam.h / 800)[hit][:, None]
        floor = floor * (1 - m * (1 - np.array([0.10, 0.17, 0.40], F)))
    if lights:
        q = np.zeros_like(p)
        q[:, 1] = 1
        near = np.zeros(len(p), bool)
        for L in lights:
            near |= ((p - np.array(L[:3], F)) ** 2).sum(1) < L[6] ** 2
        floor[near] += lin(np.array([150, 150, 150], F) / 255) * light_at(p[near], q[near], lights)
    col[hit], z[hit] = floor, t[hit]
    return col.reshape(-1, 3), z.reshape(-1)


def shade(albedo, n, pos, lights):
    return albedo * (AMBIENT * (0.75 + 0.25 * n[:, 1:2]) + SUNLIGHT * 1.6 * np.clip(n @ SUN, 0, 1)[:, None] + 0.8 * light_at(pos, n, lights))


def render(job, s, tex):
    v = job["views"][s["view"]]
    cam = Camera(v["eye"], v["look"], job["fov_deg"], job["size"])
    body = body_tris(job, job["poses"][str(s["frame"])])
    parts = []
    for p in s["parts"]:
        own = job["body"]["shapes"].get(p.get("body"))  # 照着角色部件复制出来的
        if own:
            t = transform(limb(own), p["cf"], np.array(p["size"], F) / np.array(job["body"]["sizes"][p["body"]], F))
        else:
            t = transform(SHAPES[p["shape"]], p["cf"], p["size"])
        n = outward(t, t.reshape(-1, 3).mean(0))
        parts.append((t, corner_normals(t, n, bool(own) or p["shape"] in SMOOTH), p))
    casters = [t for t, _, _ in body] + [t for t, _, p in parts if p["shadow"] and p["alpha"] > 0.5]
    col, zbuf = background(cam, job["ground"], np.concatenate(casters) if casters else [], s["lights"])
    glow = np.zeros_like(col)

    def surface(items):
        """items: [(三角形, 法线, 每三角形的线性颜色, 材质)] → 每像素的颜色、深度"""
        t = np.concatenate([x[0] for x in items])
        n = np.concatenate([x[1] for x in items])
        own = np.repeat(np.arange(len(items)), [len(x[0]) for x in items])
        front = ((cam.eye - t.mean(1)) * outward_mean(n)).sum(1) > 0
        k, pix, b, z = raster(cam, t[front])
        k = np.flatnonzero(front)[k]
        nn, pos = unit((n[k] * b[..., None]).sum(1)), (t[k] * b[..., None]).sum(1)
        return own[k], pix, nn, pos, z

    solid = [(t, n, c, "Body") for t, n, c in body] + [(t, n, lin(p["color"]), p["material"]) for t, n, p in parts if p["alpha"] >= 0.99 and p["material"] not in SEE_THROUGH]
    if solid:
        own, pix, n, pos, z = surface(solid)
        order = np.lexsort((z, pix))
        first = order[np.r_[True, np.diff(pix[order]) != 0]] if len(order) else order
        first = first[z[first] < zbuf[pix[first]]]
        own, pix, n, pos, z = own[first], pix[first], n[first], pos[first], z[first]
        c = np.array([x[2] for x in solid], F)[own]
        mats = np.array([x[3] for x in solid])[own]
        lit = material(c, mats, n, pos, cam, s["lights"])
        col[pix], zbuf[pix] = lit, z
        neon = np.isin(mats, list(EMISSIVE))
        glow[pix[neon]] = lit[neon]

    # Studio 是在显示颜色（sRGB）里叠半透明的，不是线性光：深色剪影才会这么实（2026-12-27 对照截图）
    col, glow = srgb(col).astype(F), srgb(glow).astype(F)
    # 半透明的都摊成碎片：(像素, 次序, 颜色×不透明度, 挡住后面多少)
    frags = []

    def add(pix, key, z, rgb, a, emission, zoff=0.0):
        ok = (z - zoff < zbuf[pix]) & (a > 0.002)
        a = np.clip(a[ok], 0, 1)
        k, e = np.broadcast_to(key, z.shape)[ok], np.broadcast_to(emission, z.shape)[ok]
        frags.append((pix[ok], k.astype(F), rgb[ok] * a[:, None], a * (1 - e)))

    clear = [(t, n, p) for t, n, p in parts if p["alpha"] < 0.99 or p["material"] in SEE_THROUGH]
    if clear:
        own, pix, n, pos, z = surface([(t, n, None, None) for t, n, p in clear])
        c = lin(np.array([p["color"] for _, _, p in clear], F))[own]
        mats = np.array([p["material"] for _, _, p in clear])[own]
        a = np.array([p["alpha"] for _, _, p in clear], F)[own]
        rim = 1 - np.abs((unit(cam.eye - pos) * n).sum(1))
        a = np.where(mats == "ForceField", a * (0.35 + 0.65 * rim ** 2), np.where(mats == "Glass", a * (0.6 + 0.4 * rim), a))
        dist = np.array([np.linalg.norm(t.reshape(-1, 3).mean(0) - cam.eye) for t, _, _ in clear], F)[own]
        add(pix, dist, z, srgb(material(c, mats, n, pos, cam, s["lights"])), a, 0.0)

    if s["beams"]:
        q = np.array(s["beams"], F)
        ramps, skins = s.get("beam_ramp") or {}, s.get("beam_tex") or {}
        look = [json.dumps([skins.get(str(i)), str(i) in ramps]) for i in range(len(q))]  # 贴图一样的一起画
        seen = np.array([str(i) in ramps for i in range(len(q))]) | (q[:, 26:28].max(1) > 0.003)
        groups = {}
        for i in np.flatnonzero(seen & (q[:, 18:20].max(1) > 1e-4)):
            groups.setdefault((q[i, 31], look[i]), []).append(i)
        for (seg, key), rows in groups.items():
            b, (skin, ramped) = q[rows], json.loads(key)
            u = np.linspace(0, 1, max(1, int(seg)) + 1, dtype=F)[None, :, None]
            p0, p1, p2, p3 = (b[:, None, i:i + 3] for i in (0, 3, 6, 9))
            mid = p0 * (1 - u) ** 3 + 3 * p1 * u * (1 - u) ** 2 + 3 * p2 * u * u * (1 - u) + p3 * u ** 3
            side = unit(b[:, None, 12:15] * (1 - u) + b[:, None, 15:18] * u) * (b[:, None, 18:19] * (1 - u) + b[:, None, 19:20] * u) / 2
            rgba = np.concatenate([b[:, None, 20:23] * (1 - u) + b[:, None, 23:26] * u, b[:, None, 26:27] * (1 - u) + b[:, None, 27:28] * u], -1)
            if ramped:
                rgba = np.array([ramps[str(i)] for i in rows], F)
            t, attr = band(mid + side, mid - side, rgba)
            own = np.repeat(np.arange(len(b)), int(max(1, seg)) * 2)
            k, pix, w, z = raster(cam, t)
            at = (attr[k] * w[..., None]).sum(1)
            at = skinned(at, k, w, u.ravel(), len(b), skin, tex)
            zo = b[own, 30][k]
            dist = np.linalg.norm((b[:, 0:3] + b[:, 9:12]) / 2 - cam.eye, axis=1)[own][k]
            rgb = at[:, :3] * b[own, 29][k][:, None]
            add(pix, dist - zo, z, rgb, at[:, 3], b[own, 28][k], zo)
    for st in s["strips"]:
        p = np.array(st["points"], F)[None]
        t, attr = band(p[..., :3], p[..., 3:6], p[..., 6:10])
        k, pix, w, z = raster(cam, t)
        at = skinned((attr[k] * w[..., None]).sum(1), k, w, along(p[0]), 1, st.get("tex"), tex)
        add(pix, z, z, at[:, :3] * st["bright"], at[:, 3], st["emission"])
    for e in s["particles"]:
        q = np.array(e["list"], F)
        pos, vel, size, sq, rot, rgb, a, pid = q[:, :3], q[:, 3:6], q[:, 6], q[:, 7], np.radians(q[:, 8]), q[:, 9:12], q[:, 12], q[:, 13]
        r, up = np.broadcast_to(cam.r, pos.shape), np.broadcast_to(cam.u, pos.shape)
        if e["orient"] == "VelocityParallel":
            r = unit(vel)
            up = unit(np.cross(cam.eye - pos, r))
        elif e["orient"] == "VelocityPerpendicular":
            nrm = unit(vel)
            r = unit(np.cross(nrm, np.where(np.abs(nrm[:, 1:2]) < 0.9, np.array([[0, 1, 0]], F), np.array([[1, 0, 0]], F))))
            up = np.cross(nrm, r)
        c, si = np.cos(rot)[:, None], np.sin(rot)[:, None]
        r, up = r * c + up * si, up * c - r * si
        r, up = r * (size * 2 ** -sq / 2)[:, None], up * (size * 2 ** sq / 2)[:, None]
        cor = np.stack([pos - r - up, pos + r - up, pos + r + up, pos - r + up], 1)
        t = cor[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3, 3)
        k, pix, w, z = raster(cam, t)
        own = k // 2
        uv = (np.array([[[0, 0], [1, 0], [1, 1]], [[0, 0], [1, 1], [0, 1]]], F)[k % 2] * w[..., None]).sum(1)
        img = tex.get(e["texture"], tex["sparkles_main"])
        g = img[np.clip((uv[:, 1] * 128).astype(int), 0, 127), np.clip((uv[:, 0] * 128).astype(int), 0, 127)]
        dist = np.linalg.norm(pos - cam.eye, axis=1)[own]
        add(pix, dist - e["z"] + pid[own] * 1e-6, z, rgb[own] * g[:, :1] * e["bright"], a[own] * g[:, 1], e["emission"], e["z"])

    if frags:
        pix, key, src, cover = (np.concatenate(x) for x in zip(*frags))
        order = np.lexsort((-key, pix))  # 每个像素从远到近
        pix, src, cover = pix[order], src[order], cover[order]
        start = np.flatnonzero(np.r_[True, np.diff(pix) != 0]) if len(pix) else np.zeros(0, int)
        count = np.diff(np.r_[start, len(pix)])
        by = np.argsort(-count)
        start, count = start[by], count[by]
        where = pix[start]
        acc, g2 = col[where], glow[where]
        for i in range(count[0] if len(count) else 0):
            m = np.searchsorted(-count, -i, "left")  # 还有第 i 层的像素
            j = start[:m] + i
            keep = (1 - cover[j])[:, None]
            acc[:m] = acc[:m] * keep + src[j]
            g2[:m] = g2[:m] * keep + src[j]
        col[where], glow[where] = acc, g2
    return finish(col.reshape(cam.h, cam.w, 3), glow.reshape(cam.h, cam.w, 3))


def outward_mean(n):
    return n.mean(1)


def material(c, mats, n, pos, cam, lights):
    lit = shade(c, n, pos, lights)
    out = np.where((mats == "Neon")[:, None], lin(np.interp(srgb(c) * 255, NEON[:, 0], NEON[:, 1]) / 255), lit)
    ice = np.isin(mats, ["Ice", "Glass", "ForceField"])[:, None]
    grain = 0.88 + 0.24 * _GRAIN[(np.abs(pos[:, 0] + pos[:, 2]) * 40).astype(int) % 128, (np.abs(pos[:, 1]) * 40).astype(int) % 128][:, None]
    ice_light = AMBIENT + SUNLIGHT * 0.8 * (0.5 + 0.5 * n @ SUN)[:, None] + 0.8 * light_at(pos, n, lights)  # 冰透光：背光面也不发灰
    out = np.where(ice, c * np.array([0.8, 1.0, 1.05], F) * ice_light * (2.2 * grain - 1.2), out)
    rough = np.isin(mats, ["Slate", "Rock", "Basalt", "CrackedLava", "Sand", "Wood"])[:, None]
    return np.where(rough, lit * (grain - 0.1) * 0.85, out).astype(F)


_GRAIN = noise(3)


def band(a, b, attr):
    """两条边 [n, m, 3] 和中线上的属性 → 三角形和角上的属性。"""
    i = [a[:, :-1], a[:, 1:], b[:, 1:], a[:, :-1], b[:, 1:], b[:, :-1]]
    j = [attr[:, :-1], attr[:, 1:], attr[:, 1:], attr[:, :-1], attr[:, 1:], attr[:, :-1]]
    return np.stack(i, 2).reshape(-1, 3, 3), np.stack(j, 2).reshape(-1, 3, attr.shape[-1])


def along(p):
    """拖尾的每个点在整条长度上走到几成。"""
    mid = (p[:, :3] + p[:, 3:6]) / 2
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(mid, axis=0), axis=1))]
    return (d / max(d[-1], 1e-6)).astype(F)


def skinned(at, k, w, u, n, skin, tex):
    """光带、拖尾上每个像素的颜色和不透明度乘上贴图。k、w 是 raster 给的三角形和重心坐标，u 是各点在长度上的几成，n 是几条带子。"""
    img = tex.get(skin["name"]) if skin else None
    if img is None:  # 没有贴图就是一条实心带子
        return at
    ends = np.stack([u[:-1], u[1:], u[1:], u[:-1], u[1:], u[:-1]], -1).reshape(-1, 3)  # 顶点次序和 band 一样
    x = (np.tile(ends, (n, 1))[k] * w).sum(1) * skin["rep"] + skin["shift"]
    y = (np.array([[0, 0, 1], [0, 1, 1]], F)[k % 2] * w).sum(1)
    g = img[np.clip((y * 128).astype(int), 0, 127), (np.floor(x * 128).astype(int)) % 128]
    return np.concatenate([at[:, :3] * g[:, :1], at[:, 3:4] * g[:, 1:]], -1)


def finish(col, glow):
    """泛光（Studio 默认的 Bloom）：亮的特效往外晕一圈。"""
    h, w = col.shape[0] // 4, col.shape[1] // 4
    small = np.clip(glow[:h * 4, :w * 4] - 0.75, 0, 1).reshape(h, 4, w, 4, 3).mean((1, 3))
    soft = blur(small, 2.0) * 0.25 + blur(small, 6.0) * 0.12
    up = np.repeat(np.repeat(soft, 4, 0), 4, 1)
    col[:h * 4, :w * 4] += blur(up, 2.0)
    return (np.clip(col, 0, 1) * 255 + 0.5).astype(np.uint8)


def png(path, img):
    h, w = img.shape[:2]
    rows = np.concatenate([np.zeros((h, 1), np.uint8), img.reshape(h, -1)], 1).tobytes()
    chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))  # noqa: E731
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows, 3)) + chunk(b"IEND", b""))


def main(path):
    with open(path, encoding="utf-8") as f:
        job = json.load(f)
    want = {x["line"]: x["out"] for x in job["shots"]}
    tex = textures()
    with open(job["scene"], encoding="utf-8") as f:
        for i, line in enumerate(f):
            if i in want:
                png(want[i], render(job, json.loads(line), tex))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1])
