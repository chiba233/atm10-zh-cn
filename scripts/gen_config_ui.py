#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""配置界面标签汉化：扫描全部 config，逐词查词典，全部查到才输出。

这类界面（Create、AE2 等使用的 catnip ConfigScreen）没有翻译键：它把字段名 `maxCellContentShown`
按驼峰拆成 `Max Cell Content Shown`。全部 jar 里都搜不到这个字符串，语言文件处理不了，只能按最终字符串
做 dynamic 替换。

整合包里有 14000 多个配置项，手写追不上，同一个词在不同模组里的译法也会不一致。所以用逐词词典加生成器
（src/config_ui_terms.json）：

- 字段名拆成词，每个词都在词典里查到才拼出译文
- 有一个词查不到就整条跳过，保留英文
- 往词典加词后，全整合包一起生效，译法统一

替换限定在配置界面的几个类里，否则「Sound」「Client」这类通用词会改掉别的界面。

用法:
    python3 scripts/gen_config_ui.py [<实例目录>]
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'src' / 'vaultpatcher' / 'modules' / 'config_ui_generated.json'
TERMS = ROOT / 'src' / 'config_ui_terms.json'
CLASSES = ['net.createmod.catnip.config.ui.SubMenuConfigScreen',
           'net.createmod.catnip.config.ui.ConfigScreenList',
           'net.createmod.catnip.config.ui.BaseConfigScreen']
SKIP = re.compile(r'^[A-Z0-9_]+$')          # 全大写的多半是枚举值/常量，别碰


def label(key):
    s = re.sub(r'[_-]+', ' ', key)
    s = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', s)
    return ' '.join(w[0].upper() + w[1:] if w and w[0].islower() else w for w in s.split())


def main(argv):
    inst = Path(argv[0]) if argv else Path(os.environ.get('ATM_PACK_ROOT', ''))
    cfg = inst / 'config'
    if not cfg.is_dir():
        print('ℹ️ 没有 config 目录，跳过（给个实例目录或设 ATM_PACK_ROOT）')
        return 0
    terms = json.loads(TERMS.read_text(encoding='utf-8'))['terms']
    labels = set()
    for f in list(cfg.rglob('*.toml')) + list(cfg.rglob('*.cfg')):
        try:
            txt = f.read_text(encoding='utf-8', errors='replace')
        except Exception:                                          # noqa: BLE001
            continue
        for m in re.finditer(r'^\s*\[?([A-Za-z][A-Za-z0-9_.-]*)\]?\s*[=\]]', txt, re.M):
            for part in m.group(1).split('.'):
                if part and not SKIP.match(part):
                    labels.add(label(part))
    hand = ROOT / 'src' / 'vaultpatcher' / 'modules' / 'catnip_config_ui.json'
    handwritten = set()
    if hand.is_file():
        hw = json.loads(hand.read_text(encoding='utf-8'))
        handwritten = {x['key'] for b in hw[1:] for x in b.get('pairs', [])}
    pairs, skipped, single, conflict = [], 0, 0, 0
    for lb in sorted(labels):
        words = lb.split()
        # 单个词一律不译：On / Off / Client / Sound / Mode / Level / Name 等很可能同时是配置项的枚举值，
        # 译了可能被反查或写回配置文件，像 RFTools 那样崩溃。多词短语不会被当成标识符。
        if len(words) < 2:
            single += 1
            continue
        # 手写模块已经译过的，生成器不再译：两份都命中同一个 key 时，VaultPatcher 先注册的生效，而注册顺序
        # 不确定，同一个标签会出现两种译文。手写的那份优先。
        if lb in handwritten:
            conflict += 1
            continue
        # 「Xxx Max / Xxx Min」译作「上限 / 下限」，逐词直译会拼出「基础最大」「网络最大」这种残缺句。
        tail = {'Max': '上限', 'Min': '下限', 'Maximum': '上限', 'Minimum': '下限'}
        if len(words) > 1 and words[-1] in tail:
            head = [terms.get(w) for w in words[:-1]]
            if any(v is None for v in head):
                skipped += 1
                continue
            pairs.append({'key': lb, 'value': ''.join(head) + tail[words[-1]]})
            continue
        zh = [terms.get(w) for w in words]
        if not words or any(v is None for v in zh):
            skipped += 1
            continue
        pairs.append({'key': lb, 'value': ''.join(zh)})
    doc = [{'name': 'config_ui_generated_zh_cn',
            'desc': ('配置界面标签（由 gen_config_ui.py 按 src/config_ui_terms.json 逐词生成）。'
                     '这些字没有翻译键，是把字段名按驼峰拆开现拼的，只能按最终字符串替换。'
                     '有一个词查不到词典就整条跳过，不猜。'),
            'authors': 'Hoshino Yumeka', 'dynamic': True, 'i18n': False}]
    for c in CLASSES:
        doc.append({'target_class': [c], 'pairs': pairs})
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('配置项标签共 %d 个，已生成 %d 条，因缺词跳过 %d 条，'
          '因是单个词按保守模式跳过 %d 条，因手写模块已有让位 %d 条'
          % (len(labels), len(pairs), skipped, single, conflict))
    print('   → %s' % OUT.relative_to(ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
