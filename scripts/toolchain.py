#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""核对工具链，判断这次构建的产物能否按字节比对。

Pillow 的 wheel 里打包了 freetype / zlib / libpng，换一台机器就是另一套栅格化，PNG 字节不同。
所以把工具链固定在 `src/toolchain.lock.json` 里，并区分两种构建：

- 标准环境（锁文件里的镜像、Pillow 和字体）：产物字节可复现，verify_dist 按 sha256 比对。
- 其他环境：可以构建，但会明确说明不是标准环境，产物哈希不能用于比对。

用法:
    python3 scripts/toolchain.py            # 打印当前环境与差异
    python3 scripts/toolchain.py --strict   # 不是标准环境就退出 1
    python3 scripts/toolchain.py --stamp    # 输出一行指纹，写进产物报告
    python3 scripts/toolchain.py --fonts    # 只核对字体哈希（fetch_fonts.sh 最后调用）
"""
import hashlib
import json
import os
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / 'src' / 'toolchain.lock.json'


def load():
    return json.loads(LOCK.read_text(encoding='utf-8'))


def probe():
    """当前环境的状态。"""
    out = {
        'python': '%d.%d' % sys.version_info[:2],
        'platform': platform.system().lower(),
        'machine': platform.machine(),
        # 在固定容器里运行时由 workflow 设置，其他环境为空
        'container_digest': os.environ.get('ATM_TOOLCHAIN_DIGEST', ''),
    }
    try:
        import PIL
        out['pillow'] = PIL.__version__
        try:
            from PIL import features
            out['freetype'] = features.version('freetype2') or ''
        except Exception:
            out['freetype'] = ''
    except Exception:
        out['pillow'] = out['freetype'] = ''
    return out


def font_diff(lock):
    """逐个核对字体哈希。缺文件不算差异，只是没运行 fetch_fonts.sh。"""
    bad, missing = [], []
    for rel, want in lock.get('fonts', {}).items():
        if rel.startswith('_'):
            continue
        p = ROOT / rel
        if not p.is_file():
            missing.append(rel)
            continue
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        if got != want:
            bad.append((rel, want, got))
    return bad, missing


def status():
    """-> (是否标准环境, 当前状态, 差异清单)"""
    lock = load()
    env = probe()
    want = lock['canonical_env']
    diff = []
    if env['container_digest'] != want['digest']:
        diff.append('容器镜像: 期望 %s，实得 %s'
                    % (want['digest'][:19] + '…',
                       env['container_digest'][:19] + '…' if env['container_digest']
                       else '（不在锁定容器里）'))
    if env['python'] != want['python']:
        diff.append('Python: 期望 %s，实得 %s' % (want['python'], env['python']))
    if env['pillow'] and env['pillow'] != lock['pip']['pillow']:
        diff.append('Pillow: 期望 %s，实得 %s' % (lock['pip']['pillow'], env['pillow']))
    bad, missing = font_diff(lock)
    for rel, w, g in bad:
        diff.append('字体 %s 内容不符（期望 %s… 实得 %s…）' % (rel, w[:12], g[:12]))
    return (not diff), env, diff, missing


def stamp():
    """一行环境指纹，写进产物报告，出问题时能查到是哪套工具链产出的。"""
    env = probe()
    return ('python=%s pillow=%s freetype=%s platform=%s/%s container=%s'
            % (env['python'], env['pillow'] or '无', env['freetype'] or '无',
               env['platform'], env['machine'], env['container_digest'] or '无'))


def main():
    if '--stamp' in sys.argv:
        print(stamp())
        return
    if '--fonts' in sys.argv:
        bad, missing = font_diff(load())
        for rel, w, g in bad:
            print('❌ %s 内容与锁不符\n   期望 %s\n   实得 %s' % (rel, w, g))
        if missing:
            print('❌ 缺字体: %s' % ' '.join(missing))
        if bad or missing:
            sys.exit('字体与 src/toolchain.lock.json 不一致：上游换过版本，'
                     '或者这次下载不完整。核对无误后再更新锁文件。')
        print('✅ 字体逐个与 src/toolchain.lock.json 一致')
        return
    ok, env, diff, missing = status()
    print('工具链实况: %s' % stamp())
    if missing:
        print('  ℹ️ 未取的字体 %d 个（要重跑 gen_quest_banners.py 才需要）: %s'
              % (len(missing), ' '.join(Path(m).name for m in missing)))
    if ok:
        print('✅ 标准构建环境，产物字节可复现，verify_dist 可以按 sha256 硬比。')
        return
    print('⚠️ 不是标准构建环境，本次产物的 sha256 不能用于比对：')
    for d in diff:
        print('   -', d)
    print('   要可复现的产物就在锁定镜像里构建: ./scripts/build_in_container.sh')
    if '--strict' in sys.argv:
        sys.exit(1)


if __name__ == '__main__':
    main()
