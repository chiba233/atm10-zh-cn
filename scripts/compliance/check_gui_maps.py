#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""界面 XML 映射的三条规则，套用前先检查。

`gen_literal_books.py` 是全量 replace（`text.replace(en, zh)`，不带 count），以下三种情况一定出问题，
而且要等玩家打开界面才报错：

1. 同一份原文在一个文件里映射两次：第一条把两处都换掉，第二条套不上，构建失败。
2. 产生重复属性：上游标签已有 `textoffset`，又插入一个，同一个 `<button>` 有两个同名属性，blockui 报
   `Can't parse xml at: …`，玩家右键市政厅就崩溃。
3. 套用后不是合法 XML：同上，构建时看不出来，打开界面才报错。

用法:
    python3 scripts/compliance/check_gui_maps.py [<mods 目录>]
    # 缺省读 ATM_PACK_ROOT/mods
"""
import json
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
MAPS = {'structurize.json': 'structurize', 'minecolonies_gui.json': 'minecolonies'}
ATTR = re.compile(r'\b([a-zA-Z_]+)="')


def main(argv):
    mods = Path(argv[0]) if argv else Path(os.environ.get('ATM_PACK_ROOT', '')) / 'mods'
    if not mods.is_dir():
        # 没有 jar 的环境里无法检查。流水线里 jar 应已下载好，缺了说明下载或缓存出了问题，
        # 所以生成之后的环节传 GATE_STRICT=1 让它失败（同 check.py 里的 absent()）。
        if (os.environ.get('GATE_STRICT') or '').strip() not in ('', '0'):
            print('❌ 界面 XML 映射检查没跑成：没有 mods 目录 %s。'
                  '设置了 GATE_STRICT，jar 应已下载好，缺失按失败处理' % mods)
            return 1
        print('ℹ️ 跳过：没有 mods 目录（给个参数或设 ATM_PACK_ROOT）')
        return 0
    jars = {}
    for j in sorted(mods.glob('*.jar')):
        for pre in MAPS.values():
            if j.name.startswith(pre):
                jars.setdefault(pre, zipfile.ZipFile(j))
    bad = ok = 0
    skipped = []
    for mapf, pre in MAPS.items():
        p = ROOT / 'src' / 'books' / 'literal' / mapf
        if not p.is_file():
            continue
        doc = json.loads(p.read_text(encoding='utf-8'))
        if pre not in jars:
            # 有条目要查却没有 jar，记下来，最后按 GATE_STRICT 决定是否失败
            if doc.get('files'):
                skipped.append((mapf, len(doc['files'])))
            continue
        for rel, info in doc['files'].items():
            try:
                text = jars[pre].read(rel).decode('utf-8')
            except KeyError:
                print('❌ %s：jar 里没有这个文件' % rel)
                bad += 1
                continue
            seen = set()
            for en, zh in info['t']:
                if en in seen:
                    print('❌ %s：同一份原文映射了两次 %r' % (rel, en[:60]))
                    bad += 1
                seen.add(en)
                if en not in text:
                    print('❌ %s：映射套不上 %r' % (rel, en[:60]))
                    bad += 1
                names = ATTR.findall(zh)
                dup = sorted({a for a in names if names.count(a) > 1})
                if dup:
                    print('❌ %s：改出重复属性 %s（上游本来就有，别再插一个）' % (rel, dup))
                    bad += 1
                text = text.replace(en, zh)
            try:
                ET.fromstring(text.encode('utf-8'))
                ok += 1
            except Exception as e:                                 # noqa: BLE001
                print('❌ %s：套用后不是合法 XML：%s' % (rel, e))
                bad += 1
    if bad:
        print('\n共 %d 处问题。这三类都要等玩家开那个界面才炸，必须在这里拦住。' % bad)
    elif not skipped:
        print('✅ %d 个界面 XML 套用后全部合法' % ok)
    if skipped:
        # 上面的 GATE_STRICT 只处理「没有 mods 目录」。目录在、却没有该 mod 的 jar 时，上面的循环会
        # `continue` 跳过，有映射要查却一条都没查（例如指到只放了单个 mod 的 build/packsrc/<版本>/mods）。
        #
        # 按待查条目数判断，不按映射文件数：blockui 方案撤回后，structurize.json 与 minecolonies_gui.json
        # 两份映射的 files 都是空的，0 条待查是正确状态。
        msg = ('%s：%s 下没有它的 jar，%d 条映射一条都没查'
               % ('、'.join('%s（%d 条）' % s for s in skipped), mods,
                  sum(n for _, n in skipped)))
        if (os.environ.get('GATE_STRICT') or '').strip() not in ('', '0'):
            print('❌ ' + msg + '。设置了 GATE_STRICT，跳过按失败处理')
            return 1
        print('ℹ️ ' + msg + '（没声明 GATE_STRICT，只作提示）')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
