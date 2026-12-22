"""画特效贴图（跑在 Blender 自带的 Python 里，用它的 numpy）。由 `animgen textures` 调用，也可以直接跑：
  <blender 的 python> scripts/vfx_textures.py <textures.json> <输出目录> [名字...] [--sheet 预览图.png]
预览图：深色底 + 每张贴图染上示例颜色，左上角到右下角按名字顺序。"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "animgen" / "tools"))
import fx_paint as fx  # noqa: E402
import numpy as np  # noqa: E402


def one(job):
    name, spec, out = job
    img = fx.paint(spec)
    fx.write_png(Path(out) / f"{name}.png", img)
    return name, fx.stats(img, spec), img


def main():
    args = sys.argv[1:]
    sheet = None
    if "--sheet" in args:
        k = args.index("--sheet")
        sheet = args[k + 1]
        del args[k:k + 2]
    specs = json.loads(Path(args[0]).read_text(encoding="utf-8"))["textures"]
    names = args[2:] or list(specs)
    Path(args[1]).mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(6) as ex:
        done = list(ex.map(one, [(n, specs[n], args[1]) for n in names]))
    if sheet:
        C, cols = 384, 6
        rows = -(-len(done) // cols)
        S = np.full((rows * (C + 8), cols * (C + 8), 4), 255, np.uint8)
        for i, (name, _, img) in enumerate(done):
            h, w = img.shape[:2]
            k = max(1, -(-max(h, w) // C))
            f = img[:h // k * k, :w // k * k].reshape(h // k, k, w // k, k, 4).astype(float).mean((1, 3)) / 255
            tint = np.array(specs[name].get("tint", [200, 220, 255])) / 255
            cell = np.full((C, C, 3), 0.10)
            a = f[..., 3:]
            lum = f[..., :3]
            col = np.where(lum > 0.75, tint + (1 - tint) * (lum - 0.75) * 4, tint * lum / 0.75)
            x0 = (C - f.shape[1]) // 2
            cell[:f.shape[0], x0:x0 + f.shape[1]] = cell[:f.shape[0], x0:x0 + f.shape[1]] * (1 - a) + col * a
            y, x = i // cols * (C + 8), i % cols * (C + 8)
            S[y:y + C, x:x + C, :3] = (np.clip(cell, 0, 1) * 255).astype(np.uint8)
        fx.write_png(Path(sheet), S)
    print("RESULT " + json.dumps({n: s for n, s, _ in done}, ensure_ascii=False))


if __name__ == "__main__":
    main()
