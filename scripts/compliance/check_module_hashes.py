#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""核对 src/vaultpatcher/modules/ 的内容哈希。

protect.py 检查文件在不在，这里检查内容有没有变。仓库出过文件都在、内容却不对的事故：
撤回一项汉化只撤了一半，以为改好了其实改的是另一份文件。

任何模块内容变化都会让这项检查失败。失败时先确认那处改动是有意的，再运行
gen_module_hashes.py 重新记录哈希，不要改检查。

用法:
    python3 scripts/compliance/check_module_hashes.py
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def main():
    man = ROOT / 'src' / 'module_hashes.json'
    if not man.is_file():
        print('❌ 缺少 src/module_hashes.json，运行 gen_module_hashes.py 生成')
        return 1
    want = json.loads(man.read_text(encoding='utf-8'))['sha256']
    got = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
           for p in sorted((ROOT / 'src' / 'vaultpatcher' / 'modules').glob('*.json'))}
    bad = 0
    for name, h in sorted(want.items()):
        if name not in got:
            print('❌ 模块消失了：%s' % name)
            bad += 1
        elif got[name] != h:
            print('❌ 模块内容被改过：%s\n     记录的是 %s\n     实际是   %s' % (name, h[:16], got[name][:16]))
            bad += 1
    for name in sorted(set(got) - set(want)):
        print('❌ 新模块未登记：%s，运行 gen_module_hashes.py' % name)
        bad += 1
    if bad:
        print('\n共 %d 处不一致。确认改动都是有意的，再运行 '
              'scripts/compliance/gen_module_hashes.py 重新记录哈希。' % bad)
        return 1
    print('✅ 模块内容哈希：%d 个模块与清单逐字节一致' % len(want))
    return 0


if __name__ == '__main__':
    sys.exit(main())
