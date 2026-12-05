#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""把 src/ 组装成出货树（build/common/）。

`resourcepacks/`、`kubejs/`、`config/` 这些目录都是产物，每次构建时组装。组装后再运行生成器
（横幅、奖杯名、按钮等），它们直接写进这棵树。版本专属的上游文件由 gen_upstream_patches.py
单独产出到 build/upstream/<版本>/。

用法:
    python3 scripts/assemble.py
"""
import os
import shutil
import sys

import fetch_mods
import gen_vaultpatcher
import gen_vanilla_assets
from paths import COMMON, PACK, PACK_NAME, ROOT, SRC

# src 下的目录 → 出货树里的位置。
# 不含 vaultpatcher/：模块头部要写该版本实际的 jar 文件名，由 gen_vaultpatcher.py 按
# versions/db/<版本>/ 填入（见那个脚本的说明）。
# 不含 mods/：VaultPatcher 的 jar 由 fetch_mods.py 按 src/mods.lock.json 的 sha256 下载，
# 许可证正文也由它一起下载，放在 jar 旁边。
LAYOUT = [
    ('pack', 'resourcepacks/' + PACK_NAME),
    ('config', 'config'),
    ('kubejs', 'kubejs'),
    # jar 与许可证正文放在同一个目录里入库、出货：MIT 要求再分发时附上版权声明与许可全文
    ('optional-mods-pinyin', '可选mods-拼音搜索'),
]

# 这些路径是生成器的产物，不能出现在 src/ 里。
FORBIDDEN_IN_SRC = [
    'pack/assets/atm/textures/questpics',
    'pack/assets/hanhua_trophies',
    'pack/assets/hanhua_wood_names',
    'kubejs/client_scripts/pb_hanhua_tooltip.js',
    'kubejs/server_scripts/pb_hanhua_cage_migrate.js',
    'config/fancymenu/assets',
    'pack/assets/minecraft/font/default.json',
    'pack/assets/minecraft/font/uniform.json',
    'pack/pack.mcmeta',
    # 任务书里的育种公式副标题：由 gen_productive_trees_quest_lang.py 按 Productive Trees 的
    # 授粉配方写进出货树。
    'config/ftbquests/quests/lang/zh_cn/chapters/zz_hanhua_productive_trees_names.snbt',
]


def main():
    bad = [p for p in FORBIDDEN_IN_SRC if (SRC / p).exists()]
    if bad:
        sys.exit('❌ src/ 里出现了生成物，必须删掉（它们由 generate_all.sh 现产）：\n  '
                 + '\n  '.join('src/' + b for b in bad))

    if COMMON.exists():
        shutil.rmtree(COMMON)
    n = 0
    for name, dest in LAYOUT:
        s = SRC / name
        if not s.is_dir():
            sys.exit('❌ 缺 src/%s' % name)
        d = COMMON / dest
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(s, d, ignore=shutil.ignore_patterns('.DS_Store'))
        n += sum(1 for _ in d.rglob('*') if _.is_file())
    # 不依赖 mod jar 的两个生成器在这里直接运行，组装后的树才是完整的。否则只运行 assemble 的
    # 调用方（安装器测试、CI 快速检查）会拿到缺 vaultpatcher/ 和 pack.mcmeta 的树，报错看不出原因。
    newest = sorted((d.name for d in (ROOT / 'versions').iterdir()
                     if d.is_dir() and d.name[0].isdigit()),
                    key=lambda s: [int(x) for x in s.split('.')])[-1]
    gen_vaultpatcher.main(newest, COMMON)
    fetch_mods.main(COMMON)
    gen_vanilla_assets.main(os.environ.get('ATM_PACK_ROOT', ''), PACK)

    n = sum(1 for _ in COMMON.rglob('*') if _.is_file())
    print('已组装出货树: %s（%d 个文件）' % (COMMON, n))
    print('  资源包源目录: %s' % PACK)


if __name__ == '__main__':
    main()
