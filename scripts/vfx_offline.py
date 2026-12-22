"""离线预览特效（不用 Studio、不用上传贴图）：FK 方块人 + 按 vfx_templates 的同样参数画拖尾、爆开、火花、余烬、冲击环。
只用来看贴图形状、大小、有没有挡住手脚；灯光、后期、烟和真实光照要在 Studio 里看。数值抄自模板，改模板时这里也要改。

  <blender 的 python> scripts/vfx_offline.py <clip 的 out 目录> <元素> <out.png> [--old] [--frames 17,20,...]
--old：按改之前的样子画拖尾（纯色直带子），用来对比。"""

import json
import math
import re
import sys
import zlib
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "src" / "animgen" / "tools")]
import fx_paint as fx  # noqa: E402
import numpy as np  # noqa: E402

from animgen import r15  # noqa: E402
from animgen.datatypes import Candidate  # noqa: E402
from animgen.tools.motion_ops import fk_frame, ground_y  # noqa: E402
from animgen.vfx_recipes import expand  # noqa: E402

W, H = 480, 400


def read_png(p):
    d = Path(p).read_bytes()
    w, h = struct.unpack(">II", d[16:24])
    i, z = 8, b""
    while i < len(d):
        n = struct.unpack(">I", d[i:i + 4])[0]
        if d[i + 4:i + 8] == b"IDAT":
            z += d[i + 8:i + 8 + n]
        i += 12 + n
    raw = np.frombuffer(zlib.decompress(z), np.uint8).reshape(h, w * 4 + 1)[:, 1:].reshape(h, w, 4)
    return np.cumsum(raw, 1, dtype=np.uint8).astype(np.float32) / 255  # 我们自己写的 PNG 只用 Sub 滤波


def palette(el):
    s = (ROOT / "library/vfx_templates/Elements.luau").read_text(encoding="utf-8")
    b = re.search(rf"\t{el} = \{{(.*?art = \{{.*?\}}) \}}", s, re.S).group(1)
    col = {k: np.array([int(v) for v in c.split(",")]) / 255 for k, c in re.findall(r"(main|accent|core) = Color3.fromRGB\(([^)]*)\)", b)}
    num = {k: float(v) for k, v in re.findall(r"(speed|drag|rise|emission) = (-?[\d.]+)", b)}
    return {"core": np.ones(3), **col, **num, "art": dict(re.findall(r'(\w+) = "(\w+)"', b.split("art = ")[1]))}


class View:
    """和 animgen vfx 预览同方向的相机，拉近。"""

    def __init__(self):
        cam, look = np.array([3.4, 1.0, -6.6]), np.array([0, 0.0, 0])
        f = look - cam
        self.f = f / np.linalg.norm(f)
        r = np.cross(self.f, [0, 1, 0])
        self.r = r / np.linalg.norm(r)
        self.u = np.cross(self.r, self.f)
        self.cam = cam
        self.k = H * 0.5 / math.tan(math.radians(35))
        self.img = np.zeros((H, W, 3))
        self.zb = np.full((H, W), 1e9)

    def proj(self, p):
        d = np.asarray(p, float) - self.cam
        z = d @ self.f
        return W / 2 + d @ self.r / z * self.k, H / 2 - d @ self.u / z * self.k, z

    def tri(self, P, uv=None, shade=None, tex=None, color=None, bright=1, alpha=(1, 1, 1), emission=1, zoff=0.0):
        q = [self.proj(p) for p in P]
        xs, ys = [a[0] for a in q], [a[1] for a in q]
        x0, x1, y0, y1 = max(0, int(min(xs))), min(W, int(max(xs)) + 2), max(0, int(min(ys))), min(H, int(max(ys)) + 2)
        if x0 >= x1 or y0 >= y1:
            return
        X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
        if abs(den) < 1e-9:
            return
        a = ((ys[1] - ys[2]) * (X - xs[2]) + (xs[2] - xs[1]) * (Y - ys[2])) / den
        b = ((ys[2] - ys[0]) * (X - xs[2]) + (xs[0] - xs[2]) * (Y - ys[2])) / den
        c = 1 - a - b
        m = (a >= 0) & (b >= 0) & (c > 0)
        dst, zb = self.img[y0:y1, x0:x1], self.zb[y0:y1, x0:x1]
        z = a * q[0][2] + b * q[1][2] + c * q[2][2]
        m &= z - zoff < zb  # zoff 和 Roblox 的 ZOffset 同号：正数往镜头前挪
        if tex is None and uv is None:
            dst[m], zb[m] = shade, z[m]
            return
        al = a * alpha[0] + b * alpha[1] + c * alpha[2]
        L = np.ones_like(a)
        if tex is not None:
            U = a * uv[0][0] + b * uv[1][0] + c * uv[2][0]
            V = a * uv[0][1] + b * uv[1][1] + c * uv[2][1]
            th, tw = tex.shape[:2]
            s = tex[np.clip(V * th, 0, th - 1).astype(int), np.clip(U * tw, 0, tw - 1).astype(int)]
            L, al = s[..., 0], al * s[..., 3]
        al = np.where(m, al, 0)[..., None]
        col = np.clip(L[..., None] * color * bright, 0, 1.6)
        # LightEmission：1 = 加色，0 = 普通混合
        dst[:] = np.clip(dst * (1 - al * (1 - emission)) + col * al, 0, 1)

    def quad(self, c, size, ang, flat=False, **k):
        r, u = (np.array([1.0, 0, 0]), np.array([0, 0, 1.0])) if flat else (self.r, self.u)
        ca, sa = math.cos(ang), math.sin(ang)
        a, b = (r * ca + u * sa) * size / 2, (-r * sa + u * ca) * size / 2
        P = [c - a + b, c + a + b, c + a - b, c - a - b]
        T = [(0, 0), (1, 0), (1, 1), (0, 1)]
        for t in ((0, 1, 2), (0, 2, 3)):
            self.tri([P[j] for j in t], [T[j] for j in t], **k)

    def body(self, parts):
        faces = []
        for n, (R, p) in parts.items():
            if n == "HumanoidRootPart":
                continue
            R, p, h = np.array(R), np.array(p), np.array(r15.PART_SIZES[n]) / 2 * 0.94
            for ax in range(3):
                for sg in (-1, 1):
                    nrm = R[:, ax] * sg
                    c = p + nrm * h[ax]
                    if (c - self.cam) @ nrm >= 0:
                        continue
                    e, g = R[:, (ax + 1) % 3] * h[(ax + 1) % 3], R[:, (ax + 2) % 3] * h[(ax + 2) % 3]
                    base = np.array([0.85, 0.72, 0.58]) if n in ("Head", "LeftHand", "RightHand") else np.array([0.25, 0.27, 0.34]) if "Leg" in n or "Foot" in n else np.array([0.2, 0.5, 0.5])
                    faces.append(((c - self.cam) @ self.f, [c - e - g, c + e - g, c + e + g, c - e + g], base * (0.65 + 0.35 * max(0, nrm @ np.array([0.35, 0.8, -0.5])))))
        for _, q, s in sorted(faces, key=lambda x: -x[0]):
            self.tri([q[0], q[1], q[2]], shade=s)
            self.tri([q[0], q[2], q[3]], shade=s)


def ribbon(v, pts, width, a0, a1, **k):
    """pts：世界坐标点（尾 → 头）。按弧长贴图，朝向镜头。"""
    pts = np.array(pts)
    ln = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    tot = ln[-1]
    if tot < 0.2:
        return
    d = np.gradient(pts, axis=0)
    side = np.cross(d, pts - v.cam)
    side /= np.linalg.norm(side, axis=1, keepdims=True) + 1e-9
    for i in range(len(pts) - 1):
        u0, u1 = ln[i] / tot, ln[i + 1] / tot
        A, B = side[i] * width / 2, side[i + 1] * width / 2
        q = [pts[i] - A, pts[i] + A, pts[i + 1] + B, pts[i + 1] - B]
        T = [(0, u0), (1, u0), (1, u1), (0, u1)]
        al = [a0 + (a1 - a0) * u for u in (u0, u0, u1, u1)]
        for t in ((0, 1, 2), (0, 2, 3)):
            v.tri([q[j] for j in t], [T[j] for j in t], alpha=[al[j] for j in t], **k)


def main():
    args = sys.argv[1:]
    old = "--old" in args
    fr = None
    if "--frames" in args:
        i = args.index("--frames")
        fr = [int(x) for x in args[i + 1].split(",")]
        del args[i:i + 2]
    args = [a for a in args if a != "--old"]
    out, el = Path(args[0]), args[1]
    plan = json.loads((out / "vfx.json").read_text(encoding="utf-8"))
    plan, errs = expand(plan, ROOT / "library/vfx_recipes")
    assert not errs, errs
    cand = Candidate(**json.loads((out / "candidates" / f"{plan['candidate']}.json").read_text(encoding="utf-8")))
    pal, fps = palette(el), cand.fps
    look = plan.get("look") or {}
    pal["art"].update(look.get("art") or {})
    pal.update({k: np.array(c) / 255 for k, c in (look.get("colors") or {}).items()})
    stats = json.loads((ROOT / "library/vfx_textures/stats.json").read_text(encoding="utf-8"))
    specs = json.loads((ROOT / "library/vfx_textures/textures.json").read_text(encoding="utf-8"))["textures"]
    cache = {}

    def tex(name, t=0.0, var=0):
        if name not in cache:
            cache[name] = read_png(ROOT / f"library/vfx_textures/{name}.png")
        g = specs[name].get("grid", 1)
        im = cache[name]
        if g == 1:
            return im
        i = var % (g * g) if specs[name]["kind"] in ("bolt", "shard", "rock") else min(g * g - 1, int(t * g * g))
        s = im.shape[0] // g
        return im[i // g * s:i // g * s + s, i % g * s:i % g * s + s]

    marks = {m["name"]: m["frame"] for m in plan["markers"]}
    if not fr:
        hit = max((marks[e["marker"]] for e in plan["effects"] if e["template"] == "particle_burst"), default=max(marks.values()))
        fr = [hit - 4, hit - 2, hit, hit + 1, hit + 3, hit + 6]
    fk = {}

    def at(part, f):
        """小数帧也行：和游戏里 60 fps 播放一样线性插。"""
        f = min(max(f, 0), cand.frames - 1)
        i, w = int(f), f - int(f)
        for j in (i, min(i + 1, cand.frames - 1)):
            if j not in fk:
                fk[j] = fk_frame(cand, j)
        return np.array(fk[i][part][1]) * (1 - w) + np.array(fk[min(i + 1, cand.frames - 1)][part][1]) * w

    shots = []
    gy = ground_y()
    em = pal.get("emission", 1)
    tame = min(1, max(0.6, 1.25 - 0.6 * float(pal["main"] @ [0.3, 0.59, 0.11])))  # = FxKit.tame
    for f in fr:
        v = View()
        v.img[:] = np.linspace(0.30, 0.62, H)[:, None, None] * np.array([0.55, 0.75, 1.0])
        hz = int(v.proj([0, gy, 60])[1])
        v.img[hz:] = np.array([0.40, 0.42, 0.50])
        behind, front = [], []
        for e in plan["effects"]:
            p, tpl = e.get("params", {}), e["template"]
            t = (f - marks[e["marker"]]) / fps - e.get("delay", 0)
            if t < 0:
                continue
            I = p.get("intensity", 1)
            part = e.get("attach", "HumanoidRootPart")
            r = np.random.default_rng(len(part) + marks[e["marker"]])
            if tpl == "trail_layers":
                life, dur, w = p.get("lifetime", 0.3), p.get("duration", 0.4), p.get("width", 0.6)
                f0 = marks[e["marker"]] + e.get("delay", 0) * fps
                a, b = max(f0, f - life * fps), min(f, f0 + dur * fps)
                if b <= a:
                    continue
                fade = min(1, max(0, 1 - (f - b) / fps / life))
                if old:
                    P = [at(part, x) for x in np.arange(math.ceil(a), b + 0.01)]
                    behind.append(lambda P=P, w=w: [ribbon(v, P, w * s, 0.0, al, color=c, bright=br, emission=em) for s, al, c, br in
                                                    ((2.2, 0.35, pal["accent"], 1.2), (1, 0.85, pal["main"], 2.5), (0.25, 1, pal["core"], 4))] if len(P) > 1 else None)
                else:
                    P = [at(part, x) for x in np.arange(a, b + 0.01, 0.5)]
                    if len(P) < 3:
                        continue
                    P = fx.catmull([tuple(x) for x in P], False, 5)
                    tot = float(np.linalg.norm(np.diff(np.array(P), axis=0), axis=1).sum())
                    ww = w * 2.6 * min(1, tot / (w * 2.5))
                    behind.append(lambda P=P, ww=ww, fade=fade, I=I: (
                        ribbon(v, P, ww, 0.9 * fade, fade, tex=tex(pal["art"]["trail"]), color=pal["main"], bright=2.0 * I * tame, emission=em, zoff=-0.25),
                        "core" in pal["art"] and ribbon(v, P, ww * 0.45, 0.3 * fade, 0.85 * fade, tex=tex(pal["art"]["core"]), color=pal["core"], bright=2 * I, emission=em, zoff=-0.2)))
            elif tpl == "particle_burst":
                c = at(part, f)
                s, life = p.get("scale", 1), p.get("lifetime", 0.5)
                for ly in p.get("layers", ["flash", "sparks", "embers", "ring", "mist"]):
                    if ly in ("flash", "ring") and t < 0.3:
                        n, q = pal["art"][ly], t / 0.3
                        k = s * stats[n]["scale"]
                        size = (2.6 + 1.6 * q) * k if ly == "flash" else (1.5 + 4.5 * q) * k
                        al = (1 - 0.4 * max(0, (q - 0.7) / 0.3)) if ly == "flash" else 0.9 * (1 - q)
                        behind.append(lambda n=n, q=q, size=size, al=al, br=tame * (1.8 if ly == "flash" else 1.3), z=-1 if ly == "flash" else -1.2, a=r.uniform(0, 6): v.quad(c, size, a, tex=tex(n, q), color=pal["main"], bright=br * I, alpha=[al] * 3, emission=em, zoff=z))
                    if ly in ("sparks", "embers"):
                        n = pal["art"]["spark" if ly == "sparks" else "ember"]
                        cnt = int(p.get("count", 40) * I / (1 if ly == "sparks" else 3))
                        for j in range(cnt):
                            L = life * (r.uniform(0.5, 1) if ly == "sparks" else 3 * r.uniform(0.6, 1))
                            sp = pal["speed"] * s * (r.uniform(1.5, 3) if ly == "sparks" else r.uniform(0.3, 0.8))
                            d = r.normal(size=3)
                            d /= np.linalg.norm(d)
                            ang, var = r.uniform(0, 6), int(r.integers(16))
                            if t >= L:
                                continue
                            q, dr = t / L, max(pal["drag"] * (1 if ly == "sparks" else 0.5) * 0.693, 0.01)
                            pos = at(part, marks[e["marker"]]) + d * sp * (1 - math.exp(-dr * t)) / dr
                            if ly == "embers":
                                pos = pos + np.array([0, pal["rise"], 0]) * t * t / 2
                                size = 1.6 * stats[n]["scale"] * s * np.interp(q, [0, 0.12, 0.3, 1], [0, 0.3, 0.45, 0])
                                ang = r.uniform(-0.4, 0.4) if pal["rise"] > 0 else ang
                                col, br, al = pal["accent"] * (1 - q) + pal["main"] * q, 1.2, 0.8 * (1 - q)
                            else:
                                size = 0.35 * s * 1.8 * stats[n]["scale"] * np.interp(q, [0, 0.15, 1], [0, 1, 0])
                                ang = math.atan2(d @ v.u, d @ v.r) - math.pi / 2
                                col, br, al = pal["accent"], 1.6, 1 - 0.6 * q
                            front.append(lambda pos=pos, size=size, ang=ang, n=n, q=q, var=var, col=col, br=br, al=al:
                                         v.quad(pos, size, ang, tex=tex(n, q, var), color=col, bright=br * I, alpha=[al] * 3, emission=em, zoff=-0.6))
            elif tpl == "shockwave" and "ring" in p.get("parts", ["ring", "dust"]) and t < p.get("duration", 0.6):
                n, q = pal["art"]["ring"], t / p.get("duration", 0.6)
                R = p.get("radius", 8) * max(0.5, I)
                size = np.interp(q, [0, 0.35, 1], [0.5, 1.5, 2]) * R * stats[n]["scale"]
                v.quad(np.array([0, gy + 0.05, 0]), size, 0.5, flat=True, tex=tex(n, q), color=pal["main"], bright=2 * I, alpha=[0.95 - 0.45 * q] * 3, emission=em)
        fk.setdefault(f, fk_frame(cand, f))
        v.body(fk[f])
        for x in behind + front:
            x()
        shots.append(v.img)
    S = np.concatenate([np.pad(s, ((0, 0), (0, 4), (0, 0)), constant_values=1) for s in shots], 1)
    rgba = np.full((*S.shape[:2], 4), 255, np.uint8)
    rgba[..., :3] = (np.clip(S, 0, 1) * 255).astype(np.uint8)
    fx.write_png(Path(args[2]), rgba)


if __name__ == "__main__":
    main()
