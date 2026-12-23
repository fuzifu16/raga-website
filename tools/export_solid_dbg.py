# -*- coding: utf-8 -*-
"""把 STEP 按 solid 拆分导出调试 GLB（每个 solid 一个 mesh，粗网格）
配合 occl.html 做浏览器端可见性检测。
用法: python export_solid_dbg.py input.STEP out.glb
"""
import sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from step2glb_asm import read_step_colors
from shell_export import tessellate_tris
import trimesh
from trimesh.visual.material import PBRMaterial

src, dst = sys.argv[1], sys.argv[2]

shape, _ = read_step_colors(src)
groups = tessellate_tris(shape, 2.2, 0.95)
print("solid 数:", len(groups), flush=True)

scene_dict = {}
ids = {}
for idx, (key, tris) in enumerate(sorted(groups.items())):
    # 指纹：三角形 bbox 中心 + 面数（跨进程稳定，用于与精细导出匹配）
    allp = tris.reshape(-1, 3)
    center = ((allp.min(0) + allp.max(0)) / 2).tolist()
    # mesh：三角形展开成顶点（不合并顶点，避免索引错乱）
    V = allp.astype(np.float32)
    F = np.arange(len(V), dtype=np.int64).reshape(-1, 3)
    m = trimesh.Trimesh(vertices=V, faces=F, process=False)
    # 颜色编码 id（从 1 开始，避开背景 0）
    sid = idx + 1
    r = (sid & 0xFF) / 255.0
    g = ((sid >> 8) & 0xFF) / 255.0
    b = ((sid >> 16) & 0xFF) / 255.0
    m.visual = trimesh.visual.TextureVisuals(
        material=PBRMaterial(baseColorFactor=[int(r*255), int(g*255), int(b*255), 255],
                             metallicFactor=0.0, roughnessFactor=1.0, doubleSided=True))
    scene_dict["s%d" % sid] = m
    ids["s%d" % sid] = {"center": [round(c, 4) for c in center], "tris": int(len(tris))}

scene = trimesh.Scene(scene_dict)
b = scene.bounds
scene.apply_translation(-(b[0] + b[1]) / 2)
scene.export(dst)
json.dump(ids, open(dst + ".ids.json", "w"), indent=0)
print("完成: %s (%.1f MiB), %d solid" % (dst, os.path.getsize(dst)/1048576, len(ids)), flush=True)
