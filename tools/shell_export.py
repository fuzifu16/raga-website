# -*- coding: utf-8 -*-
"""STEP 装配：剔除内部零件后重新导出 GLB（只保留外形）

流程：
  1. 粗网格化整个装配，按 solid 分组三角形
  2. 全部三角形光栅化成体素 → 填实心 → 取外表层 surf_all
  3. 每个 solid 的表面体素与 surf_all 求交，得到"暴露率"
     —— 暴露率低 = 被外壳包住的内部件
  4. 只对保留的 solid 做精细网格化，按颜色分组导出 GLB

用法:
  扫描: python shell_export.py scan  input.STEP [阈值0.06]
  导出: python shell_export.py export input.STEP out.glb [阈值0.06]
"""
import os, sys, time
import numpy as np
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


# ---------------- 三角化（不带法线，检测用） ----------------
def tessellate_tris(shape, lin, ang):
    """返回 {solid_key: (N,3,3) 三角形坐标} 以及 {solid_key: TopoDS_Solid}"""
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRep import BRep_Tool
    from OCP.BRepTools import BRepTools
    from OCP.TopExp import TopExp_Explorer, TopExp
    from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
    from OCP.TopoDS import TopoDS
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    from OCP.TopLoc import TopLoc_Location

    BRepTools.Clean_s(shape)
    BRepMesh_IncrementalMesh(shape, lin, False, ang, True)

    amap = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(shape, TopAbs_FACE, TopAbs_SOLID, amap)

    groups = {}
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    nface = 0
    while exp.More():
        face = TopoDS.Face_s(exp.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is not None and tri.NbTriangles() > 0:
            trsf = loc.Transformation()
            n = tri.NbNodes()
            nodes = np.empty((n, 3), dtype=np.float64)
            for i in range(1, n + 1):
                p = tri.Node(i).Transformed(trsf)
                nodes[i - 1] = (p.X(), p.Y(), p.Z())
            nt = tri.NbTriangles()
            idx = np.empty((nt, 3), dtype=np.int64)
            for i in range(1, nt + 1):
                a, b, c = tri.Triangle(i).Get()
                idx[i - 1] = (a - 1, b - 1, c - 1)
            key = None
            try:
                lst = amap.FindFromKey(face)
                if not lst.IsEmpty():
                    key = lst.First().__hash__()
            except Exception:
                pass
            if key is None:
                key = 0
            groups.setdefault(key, []).append(nodes[idx])
            nface += nt
        exp.Next()
    print("  粗网格 %d 面 / %d 个 solid" % (nface, len(groups)), flush=True)
    return {k: np.concatenate(v) for k, v in groups.items()}


# ---------------- 体素光栅化 ----------------
def rasterize(tris, lo, scale, res, max_pts=3_000_000):
    """三角形表面光栅化到 res^3 体素（返回 bool 3D 数组）"""
    flat = np.zeros(res * res * res, dtype=bool)
    if len(tris) == 0:
        return flat.reshape(res, res, res)
    B = (tris - lo) * scale + 2.0
    e = np.stack([
        np.linalg.norm(B[:, 1] - B[:, 0], axis=1),
        np.linalg.norm(B[:, 2] - B[:, 1], axis=1),
        np.linalg.norm(B[:, 0] - B[:, 2], axis=1)], 1)
    L = e.max(1)
    nv = np.clip(np.ceil(L * 1.4).astype(np.int64), 1, 240)
    for val in np.unique(nv):
        sel_idx = np.where(nv == val)[0]
        ii, jj = np.meshgrid(np.arange(val + 1), np.arange(val + 1), indexing='ij')
        m = (ii + jj) <= val
        u = (ii[m] / val).astype(np.float64)[:, None]
        v = (jj[m] / val).astype(np.float64)[:, None]
        K = len(u)
        batch = max(1, int(max_pts / max(K, 1)))
        for s in range(0, len(sel_idx), batch):
            T = B[sel_idx[s:s + batch]]
            P = (T[:, 0:1, :]
                 + u[None, :, :] * (T[:, 1:2, :] - T[:, 0:1, :])
                 + v[None, :, :] * (T[:, 2:3, :] - T[:, 0:1, :]))
            Q = np.floor(P).astype(np.int64)
            np.clip(Q, 0, res - 1, out=Q)
            idx = (Q[..., 0] * res + Q[..., 1]) * res + Q[..., 2]
            flat[idx.ravel()] = True
    return flat.reshape(res, res, res)


def main():
    mode = sys.argv[1]
    src = sys.argv[2]
    arg3 = sys.argv[3] if len(sys.argv) > 3 else None

    from step2glb_asm import read_step_colors

    def _bbox(shape):
        from OCP.Bnd import Bnd_Box
        from OCP.BRepBndLib import BRepBndLib
        b = Bnd_Box()
        BRepBndLib.Add_s(shape, b)
        return b.Get()

    def _solid_volumes(shape):
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopAbs import TopAbs_SOLID
        from OCP.TopoDS import TopoDS
        from OCP.GProp import GProp_GProps
        from OCP.BRepGProp import BRepGProp
        out = {}
        exp = TopExp_Explorer(shape, TopAbs_SOLID)
        while exp.More():
            s = TopoDS.Solid_s(exp.Current())
            p = GProp_GProps()
            BRepGProp.VolumeProperties_s(s, p)
            out[s.__hash__()] = p.Mass()
            exp.Next()
        return out

    t0 = time.time()
    print("读取 STEP %s ..." % os.path.basename(src), flush=True)
    shape, step_colors = read_step_colors(src)
    xmin, ymin, zmin, xmax, ymax, zmax = _bbox(shape)
    lo = np.array([xmin, ymin, zmin], dtype=np.float64)
    xlen, ylen, zlen = xmax - xmin, ymax - ymin, zmax - zmin
    span = max(xlen, ylen, zlen)
    res = 190
    scale = (res - 4) / span
    print("包围盒 %.0fx%.0fx%.0f mm，1格=%.2fmm，读取 %.0fs" %
          (xlen, ylen, zlen, 1 / scale, time.time() - t0), flush=True)

    groups = tessellate_tris(shape, 2.2, 0.95)

    # 全装配实心体
    all_tris = np.concatenate([v for v in groups.values()])
    print("光栅化整体 %d 三角形..." % len(all_tris), flush=True)
    all_shell = rasterize(all_tris, lo, scale, res)
    all_filled = ndimage.binary_fill_holes(all_shell)
    # 外部空气（可达空间）及其 1 格邻域：碰到它的零件表面就是"看得见"的
    air_reach = ndimage.binary_dilation(~all_filled, np.ones((3, 3, 3), dtype=bool))
    print("装配实体体素 %d，外部空气邻域 %d  (%.0fs)" %
          (all_filled.sum(), air_reach.sum(), time.time() - t0), flush=True)
    del all_tris, all_shell

    # 每个 solid：实心中接触外部空气的比例 = 可见率
    # 只跟封闭内腔 / 其他零件接触的零件 = 内部件 → 剔除
    report = []
    for key, tris in groups.items():
        sv = rasterize(tris, lo, scale, res)
        if sv.sum() == 0:
            report.append((key, 1.0, 0, len(tris)))
            continue
        # 局部窗口内计算，避免每次操作整个网格
        nz = np.nonzero(sv)
        mn = [max(0, int(a.min()) - 3) for a in nz]
        mx = [min(sv.shape[i], int(nz[i].max()) + 4) for i in range(3)]
        win = tuple(slice(a, b) for a, b in zip(mn, mx))
        svw = sv[win]
        fvw = ndimage.binary_fill_holes(svw)
        surfw = fvw & ~ndimage.binary_erosion(fvw)
        if surfw.sum() == 0:
            report.append((key, 1.0, int(sv.sum()), len(tris)))
            continue
        exposed = float((fvw & air_reach[win]).sum()) / float(surfw.sum())
        exposed = min(exposed, 1.0)
        report.append((key, exposed, int(sv.sum()), len(tris)))
    report.sort(key=lambda r: r[1])

    if mode == 'scan':
        thr = float(arg3) if arg3 else 0.05
    else:
        thr = float(sys.argv[6]) if len(sys.argv) > 6 else 0.05
    keep = [k for k, r, n, t in report if r >= thr]
    print("\n=== 暴露率报告（阈值 %.3f）===" % thr, flush=True)
    for k, r, n, t in report:
        tag = "保留" if r >= thr else "内部件→剔除"
        print("  solid %-20d 暴露率=%6.2f%%  表面体素=%6d  三角=%6d  %s" % (k, r * 100, n, t, tag), flush=True)
    tot_tri = sum(t for k, r, n, t in report)
    drop_tri = sum(t for k, r, n, t in report if r < thr)
    print("\n共 %d 件：保留 %d，剔除 %d" % (len(report), len(keep), len(report) - len(keep)), flush=True)
    print("三角面：总 %d，剔除 %d (%.1f%%)" %
          (tot_tri, drop_tri, 100.0 * drop_tri / max(tot_tri, 1)), flush=True)

    if mode == 'scan':
        print("总耗时 %.0fs" % (time.time() - t0))
        return

    # ---------- 导出：只网格化保留的 solid ----------
    dst = arg3
    lin = float(sys.argv[4]) if len(sys.argv) > 4 else 0.40
    ang = float(sys.argv[5]) if len(sys.argv) > 5 else 0.26
    thr_export = float(sys.argv[6]) if len(sys.argv) > 6 else 0.06

    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopoDS import TopoDS

    # 从 shape 里按 hash 找回保留的 solid，组成 compound
    solid_map = {}
    ex = TopExp_Explorer(shape, TopAbs_SOLID)
    while ex.More():
        s = TopoDS.Solid_s(ex.Current())
        solid_map[s.__hash__()] = s
        ex.Next()

    keep = [k for k, r, n, t in report if r >= thr]

    # 外部 keep 文件（浏览器可见性检测输出）：指纹 = (bbox中心, 面数)
    keep_file = sys.argv[7] if len(sys.argv) > 7 else None
    if keep_file:
        import json as _json
        kf = _json.load(open(keep_file))
        fp_map = {}
        for key, tris in groups.items():
            allp = tris.reshape(-1, 3)
            c = (allp.min(0) + allp.max(0)) / 2
            fp_map.setdefault((tuple(np.round(c, 4)), len(tris)), key)
        keep = []
        miss = 0
        for it in kf:
            k = fp_map.get((tuple(it['center']), it['tris']))
            if k is not None:
                keep.append(k)
            else:
                miss += 1
        print("keep_file: %d/%d 指纹匹配成功" % (len(keep), len(kf)), flush=True)
        if miss:
            print("  未匹配 %d 个" % miss, flush=True)

        # 保守校验：不可见件只有"包围盒完全被某可见件包住"才删。
        # 贴合外壳表面的螺钉/垫圈正交扫描时被外壳像素盖住会误判为不可见，这里救回来。
        from OCP.Bnd import Bnd_Box
        from OCP.BRepBndLib import BRepBndLib
        TOL = 2.0
        def _bb(shape):
            b = Bnd_Box()
            BRepBndLib.Add_s(shape, b)
            return b.Get()
        vis_boxes = [_bb(solid_map[k]) for k in keep if k in solid_map]
        rescued = 0
        for k, s in solid_map.items():
            if k in keep:
                continue
            g = _bb(s)
            contained = any(all(g[i] >= vb[i] - TOL and g[i + 3] <= vb[i + 3] + TOL
                                for i in range(3)) for vb in vis_boxes)
            if not contained:
                keep.append(k)
                rescued += 1
        if rescued:
            print("  保守校验：救回 %d 个贴合外表面的不可见件" % rescued, flush=True)

    builder = BRep_Builder()
    comp = TopoDS_Compound()
    builder.MakeCompound(comp)
    added = 0
    for k in keep:
        s = solid_map.get(k)
        if s is not None:
            builder.Add(comp, s)
            added += 1
    print("导出 %d/%d 个 solid..." % (added, len(solid_map)), flush=True)

    from step2glb_asm import tessellate_shape, merge_pos_normal, fallback_color
    faces = tessellate_shape(comp, lin, ang)
    print("  精细网格 %d 个面块" % len(faces), flush=True)

    # 体积（分档配色需要）
    solid_vol = _solid_volumes(comp)

    groups2 = {}
    for verts, tris, normals, skey, face in faces:
        col = None
        if skey in step_colors:
            c = step_colors[skey]; col = (c[0], c[1], c[2], 0.25, 0.5)
        elif face.__hash__() in step_colors:
            c = step_colors[face.__hash__()]; col = (c[0], c[1], c[2], 0.25, 0.5)
        if col is None and skey in solid_vol:
            col = fallback_color(solid_vol[skey])
        if col is None:
            col = (0.55, 0.58, 0.62, 0.3, 0.5)
        groups2.setdefault(col, []).append((verts, tris, normals))

    import trimesh
    from trimesh.visual.material import PBRMaterial
    merged = {}
    total_tris = total_verts = 0
    for col, items in groups2.items():
        Vs, Ns, Fs, off = [], [], [], 0
        for verts, tris, normals in items:
            Vs.append(np.asarray(verts, dtype=np.float32))
            Ns.append(np.asarray(normals, dtype=np.float32))
            Fs.append(np.asarray(tris, dtype=np.int64) + off)
            off += len(verts)
        vs = np.concatenate(Vs); ns = np.concatenate(Ns); fs = np.concatenate(Fs)
        mvs, mns, mfs = merge_pos_normal(vs, ns, fs)
        merged[col] = (mvs, mns, mfs)
        total_tris += len(mfs); total_verts += len(mvs)

    print("  合计 %d 三角面 / %d 顶点" % (total_tris, total_verts), flush=True)

    scene_dict = {}
    for idx, (col, (mvs, mns, mfs)) in enumerate(sorted(merged.items())):
        mesh = trimesh.Trimesh(vertices=mvs, faces=mfs, vertex_normals=mns, process=False)
        r, g, b, met, rgh = col
        lr, lg, lb = r ** 2.2, g ** 2.2, b ** 2.2
        mesh.visual = trimesh.visual.TextureVisuals(
            material=PBRMaterial(
                baseColorFactor=[int(lr * 255), int(lg * 255), int(lb * 255), 255],
                metallicFactor=met, roughnessFactor=rgh, doubleSided=True))
        scene_dict["part_%02d" % idx] = mesh
        print("    part_%02d: %d 面" % (idx, len(mfs)), flush=True)

    scene = trimesh.Scene(scene_dict)
    b = scene.bounds
    scene.apply_translation(-(b[0] + b[1]) / 2)
    scene.export(dst, include_normals=True)
    print("完成: %s (%.2f MiB)  总耗时 %.0fs" %
          (dst, os.path.getsize(dst) / 1048576, time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
