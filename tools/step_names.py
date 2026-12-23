# -*- coding: utf-8 -*-
"""列出 STEP 全部 shape label 的名称（含数量统计）"""
import sys
from collections import Counter
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDF import TDF_LabelSequence
from OCP.TDataStd import TDataStd_Name

path = sys.argv[1]
doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
r = STEPCAFControl_Reader()
r.SetNameMode(True)
r.ReadFile(path)
r.Transfer(doc)
st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())

seq = TDF_LabelSequence()
st.GetShapes(seq)
names = []
for i in range(1, seq.Length() + 1):
    lab = seq.Value(i)
    try:
        if st.IsSimpleShape_s(lab):
            att = TDataStd_Name()
            n = att.Get().ToExtString() if lab.FindAttribute(TDataStd_Name.GetID_s(), att) else '(无名)'
            names.append(n)
    except Exception:
        pass

print('simple shapes:', len(names))
for n, c in Counter(names).most_common(60):
    print('  %4d x %s' % (c, n))
