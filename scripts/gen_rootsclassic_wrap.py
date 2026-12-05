#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""根源经典教程书的正文：构建时按行宽预先切分，在断点插入 ASCII 空格。

RootsClassic 1.5.7 的 `ResearchPage.makeLines(String)` 自己做折行，字节码还原如下：

    for (int i = 0; i < s.length(); i++) {
        sb.append(s.charAt(i));
        if (s.charAt(i) == 32) {          // ← 只认 ASCII 空格
            words.add(sb.toString());     //   在这里切词，空格算进前一个词
            sb = new StringBuilder();
        }
    }
    for (String w : words) {
        width += font.width(w);
        if (width > 160) { lines.add(cur); cur = w; width = font.width(w); }
        else cur += w;
    }

它只在 ASCII 空格处切词。中文没有 ASCII 空格，整段是一个「词」，宽度总是超过 160，整段画成一行
超出书页。

所以往中文里插 ASCII 空格。`makeLines` 把空格算进前一个词，也就是该行最后一个词，行尾的空格看不见。
把每段预先切成刚好一行宽的块，块之间插一个空格，模组切出的行就与这里算的一致，没有多余空隙。

每行连同行尾空格必须 ≤ 160px：模组先加宽度再判断 `> 160`，等于 160 不换行。所以行内容的预算是
160 − 空格(6) = 154。

正文只用到三类字符，宽度都往大了取（行可以排不满，但不能溢出）：

  - CJK 与全角标点  9px    unifont 的全角字形，MC 里 advance 固定为 9
  - ASCII           6px    原版位图字体里最宽的是 6
  - 其余            9px    保守取值

本包自带的字形 provider（CJK 标点、二字线、省略号）在这 81 条正文里没有用到（用 rcchars 核对过）。
以后用到时，`WIDE` 按 9 估计如果偏小会溢出，所以下面的自检按模组的算法重新量每一行，超过 160 就报错。

用法:
    python3 scripts/gen_rootsclassic_wrap.py
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PACK, ROOT, need_common                          # noqa: E402

LANG = 'assets/rootsclassic/lang/zh_cn.json'
KEY = re.compile(r'\.page\d+info$')

MOD_LIMIT = 160          # ResearchPage.makeLines 里的常数

# 160 是从下面这几份 jar 的字节码里逐份读出的（sipush 160，后面紧跟 if_icmple）。模组升级后这个数
# 可能变，行宽会全部算错且不报错。所以只认这里记录的 jar，出现没登记的 jar 就失败。
# 新 jar 要重新读字节码确认后才能加进来。
JAR_PREFIX = 'rootsclassic'
VERIFIED_JARS = {
    # fileID: sha256
    7886347: '9407e843601bf5998c8f24b608f70a510b3727d2f3b8bef9753348a3147ba83d',
    8860609: '29d8a909126a93947197ab4b7b8c0bfa779b0f0eeeb0068423254ffb9631c7dc',
}
SPACE = 6                # ASCII 空格按 ASCII 上限算，同样是往大了估
BUDGET = MOD_LIMIT - SPACE

# 行首禁则：这些收尾标点不许出现在行首（中文排版的避头尾）
NO_LINE_START = '、。，；：？！）〕》」』】…‥·%》”’'


def adv(ch):
    return 6 if ord(ch) < 128 else 9


def width(s):
    return sum(adv(c) for c in s)


def wrap(s):
    """把一段正文切成若干行，每行内容宽度 ≤ BUDGET。"""
    lines, cur, w = [], '', 0
    for ch in s:
        cw = adv(ch)
        if w + cw > BUDGET and cur:
            lines.append(cur)
            cur, w = '', 0
        cur += ch
        w += cw
    if cur:
        lines.append(cur)

    # 避头尾：行首是收尾标点时，把上一行末尾那个字挪下来（只往窄了挪，不会撑破预算）
    for i in range(1, len(lines)):
        while (lines[i] and lines[i][0] in NO_LINE_START
               and len(lines[i - 1]) > 1
               and width(lines[i - 1][-1]) + width(lines[i]) <= BUDGET):
            lines[i] = lines[i - 1][-1] + lines[i]
            lines[i - 1] = lines[i - 1][:-1]

    # 断点正好落在原有空格上时，那个空格直接当分隔用，不再多插一个
    return [x.strip(' ') for x in lines if x.strip(' ')]


def make_lines(s):
    """照抄 ResearchPage.makeLines，用来核对插入的空格切出的正是预期的行。"""
    words, sb = [], ''
    for ch in s:
        sb += ch
        if ch == ' ':
            words.append(sb)
            sb = ''
    words.append(sb)
    out, cur, w = [], '', 0
    for wd in words:
        w += width(wd)
        if w > MOD_LIMIT:
            out.append(cur)
            cur, w = wd, width(wd)
        else:
            cur += wd
    out.append(cur)
    return out


def check_jar_pinned():
    """确认各版本记的 RootsClassic 还是当初读出 160 的那一份。"""
    seen = {}
    for p in sorted((ROOT / 'versions' / 'db').glob('*/jars.json')):
        jars = json.loads(p.read_text(encoding='utf-8')).get('jars') or {}
        for name, meta in jars.items():
            if name.lower().startswith(JAR_PREFIX):
                seen[p.parent.name] = (name, meta.get('sha256'), meta.get('fileID'))
    if not seen:
        raise SystemExit('❌ versions/db/*/jars.json 里找不到 %s，无法确认 makeLines '
                         '的行宽常数还是不是 %d' % (JAR_PREFIX, MOD_LIMIT))
    bad = {v: s for v, s in seen.items()
           if VERIFIED_JARS.get(s[2]) != s[1]}
    if bad:
        raise SystemExit(
            '❌ RootsClassic 换了一份没登记过的 jar，%d 这个行宽常数必须重新从字节码里'
            '读一遍\n'
            '   （javap -c elucent/rootsclassic/research/ResearchPage.class，'
            '看 makeLines 里 if_icmple 前面那个 sipush）\n'
            '   读出来仍是 %d，才把它加进 VERIFIED_JARS。不是的话改 MOD_LIMIT。\n'
            '   已登记：%s\n   没登记：%s'
            % (MOD_LIMIT, MOD_LIMIT,
               '、'.join('fileID %d' % f for f in sorted(VERIFIED_JARS)),
               ' / '.join('%s→%s' % (v, s) for v, s in sorted(bad.items()))))
    return seen


def main():
    need_common()
    pinned = check_jar_pinned()
    p = PACK / LANG
    if not p.is_file():
        raise SystemExit('❌ 出货树里没有 %s，先运行 assemble.py' % LANG)
    d = json.loads(p.read_text(encoding='utf-8'))

    done = skipped = 0
    widest = 0
    most = ('', 0)
    for k, v in d.items():
        if not KEY.search(k) or not isinstance(v, str):
            continue
        # 已经能切开的不处理：本来就不满一行的短文本，以及处理过的文本（否则重复运行会一层层加空格）。
        if all(width(ln) <= MOD_LIMIT for ln in make_lines(v)):
            skipped += 1
            continue
        lines = wrap(v)
        out = ' '.join(lines)
        got = make_lines(out)                      # 自检①：模组切出的行与这里算的一致
        # 行尾的空格被模组算进词里，会留在行末，屏幕上看不见，比对时去掉
        if [x.rstrip(' ') for x in got] != lines:
            raise SystemExit('❌ %s：模组切出来的行与预期不一致\n  预期 %r\n  实际 %r'
                             % (k, lines, got))
        for ln in got:                             # 自检②：每行不许超（行尾空格已含在里面）
            if width(ln) > MOD_LIMIT:
                raise SystemExit('❌ %s：这一行 %dpx，超过 %dpx：%r'
                                 % (k, width(ln), MOD_LIMIT, ln))
        widest = max(widest, max(width(x) for x in got))
        if len(got) > most[1]:
            most = (k, len(got))
        d[k] = out
        done += 1

    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tail = ('｜最宽的一行 %dpx/%dpx｜最多的一条 %d 行（%s）'
            % (widest, MOD_LIMIT, most[1], most[0].split('.')[-2])) if done else ''
    print('根源经典教程书折行：改写 %d 条（%d 条无需处理：短到不满一行，或已经切得开）%s'
          '｜行宽常数已对 %d 个版本的 jar 核过'
          % (done, skipped, tail, len(pinned)))


if __name__ == '__main__':
    main()
