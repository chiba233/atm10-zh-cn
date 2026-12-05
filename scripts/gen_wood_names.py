# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""精致存储（Sophisticated Storage）木桶、箱子的木头名生成器。

sophisticatedstorage 1.5.80 反编译（`WoodStorageBlockItem.getDisplayName` / `GenericWoodStorageHelper`）：

    getDisplayName(id, woodType):
        # 第二个参数是一个空格，不是内容
        return Component.translatable(id, getWoodDisplayName(woodType), " ")

    getWoodDisplayName(woodType):
        key = "wood_name.sophisticatedstorage." + woodName.translationKeyName()
        return Component.translatableWithFallback(key, prettify(woodName.path))

`block.sophisticatedstorage.barrel` = `"%s%sBarrel"`，第一个 %s 是木头名，第二个 %s 只是分隔空格。
中文不需要这个空格，所以译文只保留一个 %s。补成 %s%s 会显示成「限类Pink Ipe 木桶 I」。

jar 里只定义了 11 种原版木头的 `wood_name.*`。模组木头（productivetrees 等）没有键，
`translatableWithFallback` 会回退成美化后的英文注册名（"Jackfruit" / "Pink Ipe"）。

键名格式（实测）：`/data get entity @s SelectedItem` 得到的 NBT 是
`"sophisticatedstorage:wood_type": "productivetrees:red_banana"`，字节码里 `translationKeyName` 的拼接是
`\\u0001.\\u0001`（namespace + "." + path），所以：

  * 原版木头   → `wood_name.sophisticatedstorage.oak`
  * 模组木头   → `wood_name.sophisticatedstorage.productivetrees.red_banana`

译名从该木头的木板名推导，整合包里木板名基本都已翻译：

    橡木木板 → 橡木     云杉木板 → 云杉木     竹板 → 竹     绯红菌板 → 绯红菌

规则：结尾 `木木板` 去掉 `木板`。结尾 `木板` 去掉 `板`。结尾 `板` 去掉 `板`。
本包 `assets/sophisticatedstorage/lang/zh_cn.json` 里手写的键优先，生成器不覆盖（11 种原版木头的译名是手定的）。

用法:
    python3 scripts/gen_wood_names.py --scan "<实例目录>"   # 刷新快照并生成
    python3 scripts/gen_wood_names.py                       # 只按快照生成（CI）
"""
import json
import os
import re
import sys
import zipfile
from pathlib import Path

import vanilla
from paths import COMMON, PACK, snapshot
ROOT = Path(__file__).resolve().parent.parent
# v2 的候选只认实际安装的 jar 与 KubeJS。改名让含 PACK 数据的旧快照自动失效。
SNAPSHOT = snapshot('wood_planks_names_v2.json')

HAND = PACK / 'assets' / 'sophisticatedstorage' / 'lang' / 'zh_cn.json'
OUT = PACK / 'assets' / 'hanhua_wood_names' / 'lang' / 'zh_cn.json'

PLANKS_RE = re.compile(r'^block\.([a-z0-9_-]+)\.([a-z0-9_/]+)_planks$')
CJK = re.compile(r'[一-鿿]')


def wood_from_planks(zh):
    """木板名 → 木头名。"""
    if zh.endswith('木木板'):
        return zh[:-2]
    if zh.endswith('木板'):
        return zh[:-1]
    if zh.endswith('板'):
        return zh[:-1]
    return zh


def scan(instance):
    inst = Path(instance)
    mcroot = inst.parent.parent
    jar_en, jar_zh, pack_zh, kube_zh = {}, {}, {}, {}

    def load(raw):
        try:
            return json.loads(raw.decode('utf-8-sig'))
        except Exception:
            return {}

    def take(d, sink):
        for k, v in d.items():
            if isinstance(v, str) and PLANKS_RE.match(k):
                sink.setdefault(k, v)

    for jar in sorted((inst / 'mods').glob('*.jar')):
        try:
            zf = zipfile.ZipFile(jar)
        except Exception:
            continue
        with zf:
            for n in zf.namelist():
                if not n.startswith('assets/'):
                    continue
                if n.endswith('/lang/en_us.json'):
                    take(load(zf.read(n)), jar_en)
                elif n.endswith('/lang/zh_cn.json'):
                    take(load(zf.read(n)), jar_zh)

    take(vanilla.client_en(inst), jar_en)
    take(vanilla.client_zh(inst), jar_zh)

    for base, sink in ((PACK, pack_zh), (COMMON / 'kubejs' / 'assets', kube_zh)):
        for p in base.rglob('lang/zh_cn.json'):
            take(json.loads(p.read_text(encoding='utf-8')), sink)

    snap = {}
    # PACK 里有许多未安装模组的备用译文，不能证明木板实际存在，否则不同模组的同名木头会造成裸名歧义。
    # 候选由 jar 与 KubeJS 决定，PACK 只提供译名。
    installed = set(jar_en) | set(jar_zh) | set(kube_zh)
    for key in sorted(installed):
        zh = pack_zh.get(key) or kube_zh.get(key) or jar_zh.get(key)
        if not zh or not CJK.search(zh):
            continue                       # 木板名本身没汉化 → 推不出中文木头名
        snap[key] = zh
    SNAPSHOT.write_text(json.dumps(snap, ensure_ascii=False, indent=0, sort_keys=True) + '\n',
                        encoding='utf-8')
    print('快照: %d 种木板 -> %s' % (len(snap), SNAPSHOT))
    return snap


def build(snap):
    # 模组注册 WoodType 有两种写法，键名不同，两种都要覆盖：
    #   new WoodType("productivetrees:red_banana", …) → wood_name.….productivetrees.red_banana
    #   new WoodType("bloom", …)                      → wood_name.….bloom
    # （deeperdarker 的繁花木是裸名写法，只发带命名空间的键不生效）
    hand = json.loads(HAND.read_text(encoding='utf-8')) if HAND.exists() else {}
    full, bare = {}, {}
    for key, zh in snap.items():
        m = PLANKS_RE.match(key)
        ns, path = m.group(1), m.group(2)
        name = wood_from_planks(zh)
        if ns != 'minecraft':
            full['wood_name.sophisticatedstorage.%s.%s' % (ns, path)] = name
        bare.setdefault('wood_name.sophisticatedstorage.' + path, {}).setdefault(name, []).append(ns)

    out, dropped, skipped = dict(full), [], 0
    for k in list(out):
        if k in hand:                     # 手写键已有明确所有者，不再参与生成或歧义统计
            del out[k]
            skipped += 1
    for k, vals in bare.items():
        if k in hand:
            skipped += 1
            continue
        if len(vals) > 1:                 # 不同模组同名木头、译名还不一样 → 宁可显英文也不张冠李戴
            dropped.append((k, sorted(vals)))
            continue
        out[k] = next(iter(vals))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(dict(sorted(out.items())), ensure_ascii=False, indent=2) + '\n',
                   encoding='utf-8')
    print('生成: %d 条 -> %s（手写优先跳过 %d，裸名歧义丢弃 %d）'
          % (len(out), OUT.relative_to(ROOT), skipped, len(dropped)))
    for k, vals in sorted(dropped)[:15]:
        print('  歧义 %-52s %s' % (k.split('storage.')[1], ' / '.join(vals)))


def refresh_zh(snap):
    """快照里的译文一律按当前资源包重新取（键就是 lang key）。"""
    pack_zh = {}
    for base in (PACK, COMMON / 'kubejs' / 'assets'):
        for q in base.rglob('lang/zh_cn.json'):
            try:
                d = json.loads(q.read_text(encoding='utf-8'))
            except Exception:
                continue
            for k, v in d.items():
                if isinstance(v, str):
                    pack_zh.setdefault(k, v)
    n = 0
    for k in list(snap):
        zh = pack_zh.get(k)
        if zh and zh != snap[k]:
            snap[k] = zh
            n += 1
    if n:
        print('  译文以资源包为准刷新了 %d 条' % n)
    return snap


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--scan':
        data = scan(sys.argv[2])
    else:
        if not SNAPSHOT.exists():
            # 快照不存在就扫描：ATM_PACK_ROOT 指向的整合包实例是数据来源
            root = os.environ.get('ATM_PACK_ROOT')
            if not root or not (Path(root) / 'mods').is_dir():
                sys.exit('缺少快照 %s。设置 ATM_PACK_ROOT，或运行 --scan <实例目录>' % SNAPSHOT)
            data = scan(root)
        else:
            data = json.loads(SNAPSHOT.read_text(encoding='utf-8'))
            # 快照只缓存扫描 jar 得到的木板清单，译文不缓存，否则改了资源包而没删快照，产物不会变。
            data = refresh_zh(data)
    build(data)
