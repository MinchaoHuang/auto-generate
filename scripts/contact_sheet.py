"""Blender 无界面脚本：把多行截帧拼成一张联系表（PNG），给 critic 和人看。

用法：
  blender -b --factory-startup -P scripts/contact_sheet.py -- <out.png> <cell_width> [--crop=x0,y0,x1,y1] <row1_img1,row1_img2,...> [<row2...>]
--crop：先裁出这个范围再缩放。坐标以画面中心为原点、以画面高为单位，x 向右、y 向下（和画面宽高比无关）。
每行一个体型，按时间从左到右。只用 Blender 自带的 numpy，不另装依赖。
"""

import sys

import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
out, cell_w = argv[0], int(argv[1])
rest = argv[2:]
crop = None
if rest and rest[0].startswith("--crop="):
    crop = [float(v) for v in rest[0][7:].split(",")]
    rest = rest[1:]
rows = [r.split(",") for r in rest]

cells = []
cell_h = None
for row in rows:
    imgs = []
    for path in row:
        im = bpy.data.images.load(path)
        w, h = im.size
        x0, y0, x1, y1 = 0.0, 0.0, 1.0, 1.0
        if crop:
            a = h / w
            x0, x1 = (min(1.0, max(0.0, 0.5 + v * a)) for v in (crop[0], crop[2]))
            y0, y1 = (min(1.0, max(0.0, 0.5 + v)) for v in (crop[1], crop[3]))
        cell_h = cell_h or int(round((y1 - y0) * h * cell_w / ((x1 - x0) * w)))
        # 整图缩放到“裁剪区正好是一格”，再取那一格（Blender 像素原点在左下）
        sw, sh = int(round(cell_w / (x1 - x0))), int(round(cell_h / (y1 - y0)))
        im.scale(sw, sh)
        px = np.empty(sw * sh * 4, dtype=np.float32)
        im.pixels.foreach_get(px)
        px = px.reshape(sh, sw, 4)
        cx, cy = min(int(x0 * sw), sw - cell_w), min(int((1.0 - y1) * sh), sh - cell_h)
        imgs.append(px[cy:cy + cell_h, cx:cx + cell_w].copy())
        bpy.data.images.remove(im)
    cells.append(imgs)

ncol = max(len(r) for r in cells)
gap = 4
W = ncol * cell_w + (ncol - 1) * gap
H = len(cells) * cell_h + (len(cells) - 1) * gap
sheet = np.ones((H, W, 4), dtype=np.float32)
for ri, row in enumerate(cells):
    for ci, px in enumerate(row):
        # Blender 像素原点在左下：第 0 行放在最上面
        y0 = H - (ri + 1) * cell_h - ri * gap
        x0 = ci * (cell_w + gap)
        sheet[y0:y0 + cell_h, x0:x0 + cell_w] = px

img = bpy.data.images.new("sheet", W, H, alpha=True)
img.pixels.foreach_set(sheet.ravel())
img.filepath_raw = out
img.file_format = "PNG"
img.save()
print(f"[contact_sheet] {out} {W}x{H}")
