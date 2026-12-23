# -*- coding: utf-8 -*-
"""一键流程：STEP -> 剔除内部零件 -> Draco 压缩 GLB
用法: python shell_pipeline.py <STEP路径> <输出glb> [model_name]
步骤: 粗网格导出(每solid独立) -> 浏览器21方向可见性扫描 -> 精细导出保留件 -> Draco
"""
import os, sys, json, shutil, subprocess

STEP = sys.argv[1]
OUT = sys.argv[2]
NAME = sys.argv[3] if len(sys.argv) > 3 else os.path.splitext(os.path.basename(OUT))[0]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
WORK = os.path.join(ROOT, "_work")
os.makedirs(WORK, exist_ok=True)
TMP_STEP = os.path.join(WORK, NAME + ".step")
DBG = os.path.join(WORK, NAME + "_dbg.glb")
SCAN = os.path.join(WORK, NAME + "_scan.json")
KEEP = os.path.join(WORK, NAME + "_keep.json")
SHELL = os.path.join(WORK, NAME + "_shell.glb")
URL = "http://127.0.0.1:8778/occl.html?file=%s&res=512" % os.path.relpath(DBG, ROOT).replace("\\", "/")
OCCL_RUN = r"C:\Users\fulon\WorkBuddy\2026-06-08-08-15-02\occl_run.py"


def run(cmd, **kw):
    print(">>", " ".join(str(c) for c in cmd), flush=True)
    r = subprocess.run(cmd, **kw)
    if r.returncode != 0:
        sys.exit("命令失败: %s" % cmd)


# 1. 复制到 ASCII 路径（OCP 读不了中文路径）
print("[1/4] 复制 STEP 到 ASCII 路径", flush=True)
shutil.copy(STEP, TMP_STEP)

# 2. 粗网格导出（每 solid 独立节点 + 指纹）
print("[2/4] 粗网格导出每 solid 独立节点", flush=True)
run([PY, os.path.join(ROOT, "tools", "export_solid_dbg.py"), TMP_STEP, DBG])

# 3. 浏览器扫描可见性
print("[3/4] 21 方向可见性扫描", flush=True)
run([PY, OCCL_RUN, URL, SCAN])

d = json.load(open(SCAN))
meta = json.load(open(DBG + ".ids.json"))
keep = []
for k in d["ids"]:
    if d["counts"].get(k, 0) > 0:
        m = meta["s%d" % int(k)]
        keep.append({"center": m["center"], "tris": m["tris"]})
json.dump(keep, open(KEEP, "w"))
print("  可见 %d / 全部 %d 件" % (len(keep), len(meta)), flush=True)

# 4. 精细导出 + Draco
print("[4/4] 精细导出 + Draco 压缩", flush=True)
run([PY, os.path.join(ROOT, "tools", "shell_export.py"), "export", TMP_STEP, SHELL,
     "0.40", "0.26", "1.0", KEEP])
NPX = shutil.which("npx.cmd") or shutil.which("npx") or "npx.cmd"
run([NPX, "--yes", "@gltf-transform/cli@latest", "draco", SHELL, OUT])

print("\n完成: %s (%.2f MB), 保留 %d/%d 件" %
      (OUT, os.path.getsize(OUT) / 1048576, len(keep), len(meta)), flush=True)
