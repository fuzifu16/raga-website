# -*- coding: utf-8 -*-
"""STEP 零件清单：把展开实例按体积匹配回 XCAF 原型名称"""
import sys, json, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from step2glb_asm import read_step_colors
from shell_export import tessellate_tris
import cadquery as cq
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDF import TDF_LabelSequence
from OCP.TDataStd import TDataStd_Name
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.XCAFDoc import XCAFDoc_DocumentTool


def fix_gbk(s):
    if not s or all(ord(c) < 128 for c in s):
        return s
    for enc in ('latin-1', 'cp1252'):
        try:
            t = s.encode(enc).decode('gbk')
            if all(32 <= ord(c) < 0xFFEF for c in t):
                return t
        except Exception:
            pass
    return s


src = sys.argv[1]
out_json = sys.argv[2] if len(sys.argv) > 2 else None

shape, colors = read_step_colors(src)
cq_shape = cq.Shape.cast(shape)
solids = cq_shape.Solids()
vol = {s.wrapped.__hash__(): s.Volume() for s in solids}

# 原型清单（simple shape label）
doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
r = STEPCAFControl_Reader()
r.SetNameMode(True)
r.ReadFile(src)
r.Transfer(doc)
st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
seq = TDF_LabelSequence()
st.GetShapes(seq)

protos = []  # (name, [solid volumes])
for i in range(1, seq.Length() + 1):
    lab = seq.Value(i)
    try:
        if not st.IsSimpleShape_s(lab):
            continue
    except Exception:
        continue
    sh = st.GetShape_s(lab)
    att = TDataStd_Name()
    n = att.Get().ToExtString() if lab.FindAttribute(TDataStd_Name.GetID_s(), att) else ''
    n = fix_gbk(n)
    vs = [s.Volume() for s in cq.Shape.cast(sh).Solids()]
    protos.append((n, vs))

pvols = []  # (vol, name)
for n, vs in protos:
    for v in vs:
        pvols.append((v, n))
pvols.sort(key=lambda x: x[0])

groups = tessellate_tris(shape, 2.2, 0.95)
bb = cq_shape.BoundingBox()

items = []
for key, tris in groups.items():
    v = vol.get(key, 0.0)
    allp = tris.reshape(-1, 3)
    size = allp.max(0) - allp.min(0)
    # 体积匹配：找最接近的原型 solid
    best, bestdiff = None, 1e18
    for pv, pn in pvols:
        d = abs(pv - v) / max(v, 1e-9)
        if d < bestdiff:
            best, bestdiff = pn, d
    nm = best if bestdiff < 0.02 else '(无匹配)'
    items.append({'key': key, 'name': nm, 'tris': int(len(tris)),
                  'vol': round(float(v), 0),
                  'size_mm': [round(float(x), 1) for x in size],
                  'diff': round(bestdiff, 4)})
items.sort(key=lambda x: -x['tris'])
for it in items[:250]:
    print('%7d tri  vol=%10.0f  %5.0fx%5.0fx%5.0f  diff=%.3f  %s' %
          (it['tris'], it['vol'], it['size_mm'][0], it['size_mm'][1],
           it['size_mm'][2], it['diff'], it['name'] or '(无名)'))
if out_json:
    json.dump(items, open(out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('saved', out_json)
