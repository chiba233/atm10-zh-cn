#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""任务书里的 `&` 颜色码必须合法，不合法时整段描述会被红字报错替代。

例如「遗物」那条任务显示成

    Invalid formatting! Unknown formatting symbol after &: 'M'!

原因在整合包自带的中文里：

    quest.692183ACBB2AABF7.quest_desc: ["遗物是在你的&2&Minecraft&r世界中…"]
                                                    ↑↑ &2 合法，紧跟的 &M 不合法

英文原文是 `&2&lMinecraft&r`，翻译时丢了颜色码的 `l`。同样的问题共 5 处（难得素护甲标题、开裂石头
标题、遗物描述、高级磁盘外壳描述、木头之歌的译者注），都在整合包自带中文里，都用 zz_hanhua_*.snbt
覆盖修正。

合法写法来自 ftb-library 的 `dev/ftb/mods/ftblibrary/util/TextComponentParser` 字节码：

  - `CODE_TO_FORMATTING`   0-9 a-f k l m n o r   （22 条，即原版 ChatFormatting）
  - `SPECIAL_COLOR_CODES`  z                     （彩虹色，FTB 自己加的）
  - `&#RRGGBB`             走 TextColor.parseColor
  - `\\&`                   转义成字面量的 &（报错文案里写明的写法）

其余都会报错。这份集合写死在下面：ftb-library 在每个整合包版本里都不同（2101.1.31 / .32 / .33），
固定单一哈希没有意义。FTB 加了新码时这里会误报，误报会有人查，漏报会让坏掉的任务发出去。

只在英文原文正常、中文出错时才报：中英文一样的（如 industrial_foregoing 里 URL 的 `?si=…&t=427`）
是上游自己的写法，不报。

用法:
    python3 scripts/compliance/check_quest_formatting.py <整合包根目录或 overrides 目录>
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DELTA = ROOT / 'src' / 'config' / 'ftbquests' / 'quests' / 'lang' / 'zh_cn' / 'chapters'
REL = 'config/ftbquests/quests/lang'

CODES = set('0123456789abcdefklmnorz')
HEX = re.compile(r'^#[0-9a-fA-F]{6}')
KEY = re.compile(r'^\s*([A-Za-z0-9_.]+)\s*:')


def bad_in(s):
    """s 是 snbt 文件里的原始一行，返回其中所有非法的 & 用法。"""
    out, i = [], 0
    while i < len(s):
        if s.startswith('\\\\&', i):          # 文件里的 \\& = 转义过的字面 &
            i += 3
            continue
        if s[i] == '\\':
            i += 2
            continue
        if s[i] == '&':
            r = s[i + 1:]
            if not r:
                out.append('(行尾)')
            elif HEX.match(r):
                i += 8
                continue
            elif r[0] in CODES:
                i += 2
                continue
            else:
                out.append(r[0])
            i += 1
            continue
        i += 1
    return out


def entries(path):
    """{键: [该键名下的原始行…]}。多行 [ ] 块里的行都算在同一个键上。"""
    out, cur = {}, None
    for line in path.read_text(encoding='utf-8').splitlines():
        m = KEY.match(line)
        if m:
            cur = m.group(1)
        if cur:
            out.setdefault(cur, []).append(line)
        if line.strip() in (']', '}'):
            cur = None
    return out


def collect(d):
    all_ = {}
    for p in sorted(d.glob('*.snbt')):
        for k, lines in entries(p).items():
            all_.setdefault(k, (p.name, []))[1].extend(lines)
    return all_


def main(argv):
    root = Path(argv[0]) if argv else Path(os.environ.get('ATM_PACK_ROOT', ''))
    base = root / REL
    if not (base / 'zh_cn' / 'chapters').is_dir():
        strict = (os.environ.get('GATE_STRICT') or '').strip() not in ('', '0')
        msg = '没有整合包的任务书语言目录 %s' % (base / 'zh_cn' / 'chapters')
        if strict:
            print('❌ 任务书格式码检查没跑成：%s。本环境声明了 GATE_STRICT，'
                  '整合包本该已经取好，缺了不算通过' % msg)
            return 1
        print('ℹ️ 跳过任务书格式码检查：%s（给个整合包目录或设 ATM_PACK_ROOT）' % msg)
        return 0

    zh = collect(base / 'zh_cn' / 'chapters')
    en = collect(base / 'en_us' / 'chapters')
    ours = collect(DELTA)

    bad = []
    for key, (src, lines) in sorted(zh.items()):
        # 本包覆盖过的以本包为准
        src, lines = ours.get(key, (src, lines))
        got = [c for ln in lines for c in bad_in(ln)]
        if not got:
            continue
        # 英文同一条也这样写，说明是上游的写法，不是翻译造成的
        en_bad = [c for ln in en.get(key, ('', []))[1] for c in bad_in(ln)]
        if set(got) <= set(en_bad):
            continue
        bad.append((src, key, got, ' '.join(x.strip() for x in lines)[:150]))

    # 本包新增的键（整合包里没有的）也要检查
    for key, (src, lines) in sorted(ours.items()):
        if key in zh:
            continue
        got = [c for ln in lines for c in bad_in(ln)]
        if got:
            bad.append((src, key, got, ' '.join(x.strip() for x in lines)[:150]))

    if not bad:
        print('✅ 任务书格式码：%d 个键逐条查过，没有会被 FTB 顶成红字报错的 &' % len(zh))
        return 0

    print('\n❌ 这些任务的 & 用法不合法，进游戏整段描述会被红字报错顶掉（%d 处）：\n' % len(bad))
    for src, key, got, text in bad:
        print('  %s  %s' % (src, key))
        print('     非法：%s' % '、'.join('&' + c for c in got))
        print('     %s' % text)
    print('\n合法的只有：&0-9 &a-f &k &l &m &n &o &r &z &#RRGGBB，字面量的 & 要写成 \\&。')
    print('整合包自带中文里的错，用 zz_hanhua_<章节>.snbt 覆盖掉那一条。')
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
