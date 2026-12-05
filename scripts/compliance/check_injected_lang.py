#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""检查 ATM 注入的语言文件，那才是玩家实际看到的版本。

ATM 通过 `kubejs/assets/<命名空间>/lang/zh_cn.json` 注入自己的译名，优先级高于本包资源包。本包在
`src/pack/assets/…` 里写的译名，只要 ATM 也注入了同一个键，就不会生效。2026-07-28 实测 ATM 注入 1992 个键，
其中 536 个本包也译了但写法不同，这 536 条都不生效。其中 26 个键 ATM 注入的是英文，把中文盖成了
英文（如 `Depth: %d`、`Press [Shift] for info`）。

要改这些显示名，只能改 `src/upstream/kubejs/assets/<ns>/lang/zh_cn.json.json`（对 ATM 那份的行级改写
映射），改本包资源包不起作用。

报两类问题：

1. 注入值仍是英文，玩家能看到。除去专有名（Discord/Github）、缩写（LV/MV/HV/EV/SV）、译者注释
   （`_comment`）之外，都应补进上游映射。
2. 本包译名与注入值不同，本包那份不生效。改上游映射里的注入值，或者把本包那份改成一致，
   不要在仓库里存两套名字。

运行模式：

- 缺省：只报告，总是返回 0。`bare` 的英文判定和 `KEEP_VALUES` 专有名单都可能漏判，
  这种启发式规则不直接拦截构建。
- `--strict`：①或②任一类命中就返回 1，供接入 CI 使用。

用法:
    python3 scripts/compliance/check_injected_lang.py [<实例目录>]              # 只报告
    python3 scripts/compliance/check_injected_lang.py [<实例目录>] --strict      # 报告并拦截
    # 缺省读 ATM_PACK_ROOT，再退到 build/packsrc/<最新版本>
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
CJK = re.compile('[一-鿿]')
WORD = re.compile(r'[A-Za-z]{2,}')
# 有意保留英文的：平台专有名、电压等级缩写（科技模组的惯例，且参与机器外壳名的拼接）
KEEP_VALUES = {'Discord', 'Github', 'GitHub', 'Reddit', 'CurseForge', 'Modrinth',
               'LV', 'MV', 'HV', 'EV', 'SV', 'KubeJS', 'NeoForge', 'FE'}


def instance_dir(argv):
    if argv:
        return Path(argv[0])
    env = os.environ.get('ATM_PACK_ROOT')
    if env:
        return Path(env)
    cand = sorted((ROOT / 'build' / 'packsrc').glob('[0-9]*'))
    if cand:
        return cand[-1]
    sys.exit('❌ 找不到整合包目录。给个参数，或设 ATM_PACK_ROOT。')


def main(argv):
    strict = '--strict' in argv
    argv = [a for a in argv if a != '--strict']    # 剩下的才可能是实例目录路径
    inj = instance_dir(argv) / 'kubejs' / 'assets'
    if not inj.is_dir():
        print('（%s 不存在，跳过）' % inj)
        return 0
    english, shadowed = [], []
    n_ns = n_key = 0
    for d in sorted(inj.iterdir()):
        f = d / 'lang' / 'zh_cn.json'
        if not f.is_file():
            continue
        try:
            atm = json.loads(f.read_text(encoding='utf-8-sig'))
        except Exception:                                          # noqa: BLE001
            continue
        n_ns += 1
        n_key += len(atm)
        p = ROOT / 'src' / 'pack' / 'assets' / d.name / 'lang' / 'zh_cn.json'
        ours = json.loads(p.read_text(encoding='utf-8-sig')) if p.is_file() else {}
        for k, v in atm.items():
            if not isinstance(v, str):
                continue
            if k.startswith('_') or '_comment' in k:
                continue
            bare = re.sub(r'[§&][0-9a-fk-orA-FK-OR]|%(?:\d+\$)?[a-zA-Z]|[\d\s\W_]', '', v)
            if bare and not CJK.search(v) and WORD.search(v) and v.strip() not in KEEP_VALUES:
                english.append((d.name, k, v))
            if k in ours and str(ours[k]) != str(v):
                shadowed.append((d.name, k, v, ours[k]))
    print('ATM 注入：%d 个命名空间、%d 个键' % (n_ns, n_key))
    print('① 注入值仍是英文（玩家看得见）：%d 条' % len(english))
    for ns, k, v in english[:20]:
        print('     %-24s %-44s %r' % (ns, k[-44:], v[:36]))
    print('② 本包译名与注入值不同（本包那份不生效）：%d 条' % len(shadowed))
    for ns, k, v, o in shadowed[:20]:
        print('     %-20s %-38s 注入=%-14r 本包=%r' % (ns, k[-38:], v[:14], o[:14]))
    if english or shadowed:
        print('\n要改注入值，改 src/upstream/kubejs/assets/<ns>/lang/zh_cn.json.json，'
              '改本包资源包不起作用。')
    if strict and (english or shadowed):
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
