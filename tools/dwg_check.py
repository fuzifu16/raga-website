# -*- coding: utf-8 -*-
"""DWG 健康检查：找出损坏/会导致 CAD 异常的图纸
检查项: dwg2dxf 解析错误 / 空图 / 坏样条(节点不匹配/空控制点) / 坐标异常 / 渲染失败
用法: python tools/dwg_check.py
"""
import os, glob, subprocess, tempfile, shutil, math, time

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DWG_DIR = os.path.join(PROJ, 'downloads', 'dwg')
DWG2DXF = 'C:/Users/fulon/AppData/Local/Temp/ldwg/dwg2dxf.exe'


def check_one(dwg, tmp):
    base = os.path.basename(dwg)
    t_dwg = os.path.join(tmp, 'in.dwg')
    t_dxf = os.path.join(tmp, 'out.dxf')
    shutil.copy(dwg, t_dwg)
    if os.path.exists(t_dxf):
        os.remove(t_dxf)
    r = subprocess.run([DWG2DXF, '-v0', '-o', t_dxf, t_dwg],
                       capture_output=True, timeout=300)
    errs = r.stderr.decode('utf-8', 'ignore')
    knot_warn = errs.count('knot values required')
    if not os.path.exists(t_dxf):
        return {'name': base, 'level': 'BAD', 'reasons': ['dwg2dxf转换失败']}

    import ezdxf
    from ezdxf import recover
    doc, auditor = recover.readfile(t_dxf)
    msp = doc.modelspace()
    ents = len(msp)
    types = {}
    bad_spline = dead_spline = bad_coord = nan = 0
    for e in msp:
        t = e.dxftype()
        types[t] = types.get(t, 0) + 1
        try:
            if t == 'SPLINE':
                cp = list(e.control_points)
                kn = list(e.knots)
                dg = e.dxf.degree
                if not cp:
                    dead_spline += 1
                elif kn and len(kn) != len(cp) + dg + 1:
                    bad_spline += 1
            p = None
            if t in ('ARC', 'CIRCLE', 'ELLIPSE'):
                p = e.dxf.center
            elif t == 'LINE':
                p = e.dxf.start
            elif t == 'SOLID':
                p = e.dxf.vtx0
            elif t in ('TEXT', 'MTEXT'):
                p = e.dxf.insert
            if p is not None:
                m = max(abs(float(p[0])), abs(float(p[1])))
                if math.isnan(m) or math.isinf(m):
                    nan += 1
                elif m > 1e8:
                    bad_coord += 1
        except Exception:
            bad_spline += 1

    reasons = []
    level = 'OK'
    if ents < 10:
        reasons.append('空图(仅%d个实体)' % ents); level = 'BAD'
    if bad_coord:
        reasons.append('坐标超限实体%d个' % bad_coord); level = 'BAD'
    if nan:
        reasons.append('NaN/Inf坐标%d个' % nan); level = 'BAD'
    if dead_spline:
        reasons.append('空样条%d个' % dead_spline); level = 'BAD'
    if bad_spline:
        reasons.append('坏样条%d个' % bad_spline)
        if level == 'OK':
            level = 'WARN'
    if knot_warn:
        reasons.append('knot解析警告%d处' % knot_warn)
        if level == 'OK':
            level = 'WARN'
    spl = types.get('SPLINE', 0)
    if spl > 2000:
        reasons.append('样条过多%d个(CAD易卡)' % spl)
        if level == 'OK':
            level = 'WARN'
    if not reasons:
        reasons.append('正常(%d实体,样条%d)' % (ents, spl))
    return {'name': base, 'level': level, 'reasons': reasons, 'ents': ents}


def main():
    files = sorted(glob.glob(os.path.join(DWG_DIR, '*.dwg')))
    print('total %d' % len(files), flush=True)
    tmp = tempfile.mkdtemp(prefix='dwgchk_')
    bad, warn = [], []
    try:
        for i, f in enumerate(files, 1):
            try:
                r = check_one(f, tmp)
            except Exception as ex:
                r = {'name': os.path.basename(f), 'level': 'BAD',
                     'reasons': ['检查异常: ' + str(ex)[:80]]}
            tag = {'BAD': '*** 坏', 'WARN': '!! 警', 'OK': '    好'}[r['level']]
            print('%3d/%d %s %-36s %s' % (i, len(files), tag, r['name'][:34],
                  '; '.join(r['reasons'])), flush=True)
            if r['level'] == 'BAD':
                bad.append(r['name'])
            elif r['level'] == 'WARN':
                warn.append(r['name'])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\n===== 坏图 %d 张 =====' % len(bad))
    for n in bad:
        print('  ' + n)
    print('===== 警告 %d 张 =====' % len(warn))
    for n in warn:
        print('  ' + n)


if __name__ == '__main__':
    main()
