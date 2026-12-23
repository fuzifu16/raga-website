# -*- coding: utf-8 -*-
import os, re

ROOT = r'C:\Users\fulon\raga-website'
TAG = '<script src="js/cdn.js"></script>'

# 引入了 main.js 的页面（主页面）
pages = []
for f in os.listdir(ROOT):
    if not f.endswith('.html'):
        continue
    p = os.path.join(ROOT, f)
    s = open(p, encoding='utf-8').read()
    if 'js/main.js' in s:
        pages.append((p, s))

changed = 0
for p, s in pages:
    if 'js/cdn.js' in s:
        continue
    # 插到 <head> 之后（尽早执行）
    m = re.search(r'<head[^>]*>', s)
    if not m:
        print('无head:', os.path.basename(p))
        continue
    pos = m.end()
    s2 = s[:pos] + '\n' + TAG + s[pos:]
    open(p, 'w', encoding='utf-8', newline='').write(s2)
    changed += 1
    print('已插入:', os.path.basename(p))

print('共修改:', changed, '个页面')
