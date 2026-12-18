"""Blender 无界面脚本：把多行截帧拼成一张联系表（PNG），给 critic 和人看。

用法：
  blender -b --factory-startup -P scripts/contact_sheet.py -- <out.png> <cell_width> <row1_img1,row1_img2,...> [<row2...>]
每行一个体型，按时间从左到右。只用 Blender 自带的 numpy，不另装依赖。
"""

import sys

import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
out, cell_w = argv[0], int(argv[1])
rows = [r.split(",") for r in argv[2:]]

cells = []
cell_h = None
for row in rows:
    imgs = []
    for path in row:
        im = bpy.data.images.load(path)
        w, h = im.size
        nh = int(round(h * cell_w / w))
        cell_h = cell_h or nh
        im.scale(cell_w, cell_h)
        px = np.empty(cell_w * cell_h * 4, dtype=np.float32)
        im.pixels.foreach_get(px)
        imgs.append(px.reshape(cell_h, cell_w, 4))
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
