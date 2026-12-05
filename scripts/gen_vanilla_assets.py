#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""产出资源包里必须跟随原版的文件：字体覆盖与 pack.mcmeta。

中文标点（，。：；！？「」……）在原版字体里是等宽全角，挤在一起不好看，本包用 `include/cjk-punctuations`
换成紧凑的一套：在原版的 provider 列表最前面插一条引用，后面的 provider 覆盖前面的，所以必须插在最前。

这样做需要写出原版的整份 provider 列表。写死在仓库里的话，Mojang 在 `default.json` 里加一个 provider，
这份就会把它覆盖掉且不报错。所以从原版客户端 jar 里读取，插入一条后再写出。

`pack.mcmeta` 的 `pack_format` 由 Minecraft 版本决定，写死的话，整合包换 MC 版本后资源包会被判为不兼容
并弹出警告。所以从客户端 `version.json` 的 `pack_version.resource` 读取。

用法:
    python3 scripts/gen_vanilla_assets.py <整合包实例目录> <输出目录>
"""
import json
import sys
import zipfile
from pathlib import Path

import vanilla

# 在哪几个原版字体前面插入本包的标点 provider。这是本包的设计选择，无法推导。
PREPEND = {
    'default.json': {'type': 'reference', 'id': 'minecraft:include/cjk-punctuations'},
    'uniform.json': {'type': 'reference', 'id': 'minecraft:include/cjk-punctuations'},
}


def _client_font(inst, name):
    """原版客户端 jar 里的 assets/minecraft/font/<name>"""
    loc = vanilla._local(inst)
    if loc:
        jar = loc[0]
    else:
        ver = vanilla._version_json()
        jar = vanilla._cached('client-%s.jar' % vanilla.MCVER,
                              lambda: vanilla._get(ver['downloads']['client']['url']))
    with zipfile.ZipFile(jar) as z:
        return json.loads(z.read('assets/minecraft/font/' + name).decode('utf-8-sig'))


# pack.mcmeta 的模板。`@@MCVER@@` 由 build_dist.sh 按整合包版本填入，
# pack_format 从原版客户端读取，两个版本号都不能写死。
PACK_MCMETA = {
    'pack': {
        'pack_format': None,
        'description': 'ATM10 @@MCVER@@ 汉化包 · 绿油油版（星野夢華整理）',
        'supported_formats': None,
    },
    'language': {
        'zh_cn': {'name': 'Chinese (Simplified)', 'region': 'China', 'bidirectional': False},
    },
}


def _client_version_json(inst):
    loc = vanilla._local(inst)
    if loc:
        jar = loc[0]
    else:
        ver = vanilla._version_json()
        jar = vanilla._cached('client-%s.jar' % vanilla.MCVER,
                              lambda: vanilla._get(ver['downloads']['client']['url']))
    with zipfile.ZipFile(jar) as z:
        return json.loads(z.read('version.json'))


def main(inst, out_dir):
    fmt = _client_version_json(inst).get('pack_version', {}).get('resource')
    if not isinstance(fmt, int):
        sys.exit('❌ 原版 version.json 里读不出 pack_version.resource')
    meta = json.loads(json.dumps(PACK_MCMETA))
    meta['pack']['pack_format'] = fmt
    meta['pack']['supported_formats'] = [fmt]
    (Path(out_dir) / 'pack.mcmeta').write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('  pack.mcmeta      pack_format=%d（取自原版 %s）' % (fmt, vanilla.MCVER))

    out = Path(out_dir) / 'assets' / 'minecraft' / 'font'
    out.mkdir(parents=True, exist_ok=True)
    for name, provider in PREPEND.items():
        doc = _client_font(inst, name)
        ps = doc.get('providers')
        if not isinstance(ps, list):
            sys.exit('❌ 原版 font/%s 里没有 providers 列表，格式变了' % name)
        if provider in ps:
            sys.exit('❌ 原版 font/%s 里已经有 %s 了，本包不该再插一遍' % (name, provider['id']))
        doc['providers'] = [provider] + ps
        (out / name).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n',
                                encoding='utf-8')
        print('  font/%-14s 原版 %d 个 provider + 本包 1 个' % (name, len(ps)))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
