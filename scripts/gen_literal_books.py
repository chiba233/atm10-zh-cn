#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""翻译正文写死在 JSON 里的那类书。

多数导览书（Patchouli / AE2 Guide / Oracle Index）的文本走语言文件或按语言分目录，由 `gen_books.py` 处理。
有的模组自己做了一套书：文件放在 `assets/<ns>/books/` 这类与语言无关的路径下，字段一半是语言键，一半是
写死的英文。写死的部分资源包的 `lang/zh_cn.json` 处理不了，玩家看到目录和章节名是中文、正文是英文。

只能整份文件覆盖。做法：

- 仓库里不存这些文件的副本，只存 `原文 → 译文` 的成对映射（`src/books/literal/<ns>.json`），构建时取
  jar 里的那份套用。
- 按带引号的整串替换（`"原文"` → `"译文"`），不做 JSON 解析和重排：保留上游的排版与字段顺序，而且
  herbsandharvest 有两份文件本身不是合法 JSON（尾部多一段），解析后再写出会改坏它们。
- 每份文件记录提取时的 sha1。一致时要求每条映射至少命中一次，落不下就直接失败。不一致说明上游改过，
  落不下的逐条列出，命中率低于下限同样失败。
- 只按最新版的 jar 生成，产物发给所有版本。旧版 jar 里字节不同的文件，在该版
  `versions/<版本>/pack_overrides.json` 的 `literal` 里登记，构建该版时取该版的 jar 重套同一份映射
  （见 gen_pack_overrides.py）。

用法:
    python3 scripts/gen_literal_books.py <mods 目录>
    # 不给参数就用 ATM_PACK_ROOT/mods
"""
import json
import os
import sys
from pathlib import Path

import books
from paths import COMMON, PACK, SRC

MAPS = SRC / 'books' / 'literal'
MIN_HIT = 0.90


def render(raw, info):
    """把一份映射套到上游文件的字节上，返回 (改写后的文本, 套不上的原文列表)。"""
    text = raw.decode('utf-8-sig')
    # JSON 文件按带引号的整串替换，引号限定了字段值的边界，不会改到别的字符串。
    # XML 等没有这层边界，用 raw 模式原样替换，由映射自己写足上下文
    plain = info.get('raw', False)
    lost = []
    for en, zh in info['t']:
        needle, sub = (en, zh) if plain else ('"%s"' % en, '"%s"' % zh)
        if needle in text:
            text = text.replace(needle, sub)
        else:
            lost.append(en)
    return text, lost


def main(mods_dir):
    if not MAPS.is_dir():
        print('（没有 %s，跳过）' % MAPS)
        return 0
    jars = books.Jars(mods_dir)
    n_file = n_ok = n_all = 0
    miss = []
    drift = []
    for mp in sorted(MAPS.glob('*.json')):
        spec = json.loads(mp.read_text(encoding='utf-8'))
        for rel, info in sorted(spec['files'].items()):
            raw = jars.read(rel)
            if raw is None:
                continue                       # 这一版没有这个模组
            strict = books.sha1(raw) == info['sha1']
            if not strict:
                drift.append(rel)
            text, lost = render(raw, info)
            if strict and lost:
                sys.exit('❌ %s 的一条映射套不上，但上游文件与提取时逐字节相同。\n'
                         '   这是本脚本自己的 bug。\n'
                         '   原文: %r' % (rel, lost[0][:80]))
            n_all += len(info['t'])
            n_ok += len(info['t']) - len(lost)
            miss.extend((rel, en[:60]) for en in lost)
            # assets/ 可以由资源包覆盖。data/ 只能由数据包覆盖，
            # 用整合包自带 KubeJS 的 kubejs/data
            t = (PACK / rel) if rel.startswith('assets/') else \
                (COMMON / 'kubejs' / rel)
            t.parent.mkdir(parents=True, exist_ok=True)
            t.write_text(text, encoding='utf-8')
            n_file += 1

    rate = (n_ok / n_all) if n_all else 1.0
    print('写死正文的书：%d 个文件、%d/%d 条译文落位（%.1f%%）'
          % (n_file, n_ok, n_all, rate * 100))
    if drift:
        print('  ⚠️ 上游改过（sha1 对不上）：%s' % '、'.join(sorted(set(drift))[:5]))
    for rel, en in miss[:10]:
        print('     套不上 %s ← %r' % (rel, en))
    if n_all and rate < MIN_HIT:
        sys.exit('❌ 命中率 %.1f%% 低于下限 %.0f%%，整块对不上了'
                 % (rate * 100, MIN_HIT * 100))
    return 0


if __name__ == '__main__':
    d = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.environ.get('ATM_PACK_ROOT', 'pack'), 'mods')
    sys.exit(main(d))
