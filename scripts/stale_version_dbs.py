#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""列出 VaultPatcher 库缺模块记录的整合包版本，一行一个。

`gen_vaultpatcher.py` 打包时会对每个模块查 `versions/db/<版本>/vaultpatcher.json`，查不到就失败：
没有记录，说明没对着那一版的 jar 核对过 target_class 与 key。

那项检查在构建到某一版时才报，一次只报一版，而加一个带 target_class 的模块会让五个版本同时过期。
这里一次算出哪几版缺、缺哪几个，CI 据此决定为哪些版本下载 jar 补库。

跳过的模块（SRC_ONLY / PERF_HOLD）直接从 `gen_vaultpatcher` 导入，与那项检查用同一份清单。

    python3 scripts/stale_version_dbs.py          # 缺的版本，一行一个
    python3 scripts/stale_version_dbs.py --why    # 同时打印缺哪几个模块
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
from gen_vaultpatcher import MODULES, SRC_ONLY, PERF_HOLD       # noqa: E402


def missing_by_version():
    want = sorted(p.name for p in MODULES.glob('*.json')
                  if p.name not in SRC_ONLY and p.name not in PERF_HOLD)
    out = {}
    for d in sorted((ROOT / 'versions').glob('[0-9]*')):
        f = ROOT / 'versions' / 'db' / d.name / 'vaultpatcher.json'
        # 整个库不存在属于新版本首次入库，不由这里处理。
        if not f.is_file():
            continue
        db = json.loads(f.read_text(encoding='utf-8'))
        miss = [m for m in want if m not in db]
        if miss:
            out[d.name] = miss
    return out


if __name__ == '__main__':
    for ver, miss in missing_by_version().items():
        if '--why' in sys.argv:
            print('%s 缺 %d 个：%s' % (ver, len(miss), '、'.join(miss)))
        else:
            print(ver)
