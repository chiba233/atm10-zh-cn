#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""两个整合包版本之间的英文底本漂移：上游改了哪些文案。

公共内容按某一个版本的英文写。上游升版改了正文而中文还是旧描述时，玩家读到的是一段通顺但描述的行为
不对的中文，比漏翻危险，因为看不出来。`versions/README.md` 记录的 7.1→7.2 那五条就是这样找出来的。

列出来不等于要改译文：一半是拼写修正（Ingrediant→Ingredient 之类），中文不用动。只有行为或数值真的变了，
才写进 `versions/<版本>/quest_overrides.snbt` 分叉。

这个脚本只报告，退出码总是 0，是否跟进由人判断。

用法:
    python3 scripts/check_en_drift.py 7.2 7.3
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PREVIEW = 90


def load(ver, name, required=True):
    """required=False 时文件不存在就返回 None，用于不入库的底本。

    `lang_baseline_local.json` 被 .gitignore 排除（十几万条键，随时可从 jar 重建），CI 上通常只有刚生成的
    那一版有。任务书底本入库，两版都在，是这个脚本的主要依据。
    """
    f = ROOT / 'versions' / 'db' / ver / (name + '.json')
    if not f.is_file():
        if not required:
            return None
        sys.exit('❌ 没有 %s\n   先跑: python3 scripts/build_en_baseline.py %s <该版mods目录> <该版overrides目录>'
                 % (f.relative_to(ROOT), ver))
    return json.loads(f.read_text(encoding='utf-8'))


def clip(s):
    s = ' '.join(str(s).split())
    return s if len(s) <= PREVIEW else s[:PREVIEW] + '…'


def report(title, a, b):
    added = sorted(set(b) - set(a))
    removed = sorted(set(a) - set(b))
    changed = sorted(k for k in set(a) & set(b) if a[k] != b[k])
    print('\n── %s：新增 %d，消失 %d，改动 %d（旧 %d 键 → 新 %d 键）'
          % (title, len(added), len(removed), len(changed), len(a), len(b)))
    for k in changed:
        print('   ~ %s' % k)
        print('       旧 %s' % clip(a[k]))
        print('       新 %s' % clip(b[k]))
    for k in added:
        print('   + %s  %s' % (k, clip(b[k])))
    for k in removed:
        print('   - %s  （上游删了这一条）' % k)
    return added, removed, changed


def main(old, new):
    print('英文底本漂移：ATM10 %s → %s' % (old, new))

    qa, qb = load(old, 'quest_baseline'), load(new, 'quest_baseline')
    _, _, qchanged = report('任务书（本包已有覆盖的那批键）', qa, qb)

    # 资源包 lang 有十几万条，只报告本包译过的命名空间里改了多少。这份底本不入库，经常只有一边有，
    # 这时跳过并说明，不因为它缺失而放弃整份报告。
    ra, rb = load(old, 'lang_baseline_local', False), load(new, 'lang_baseline_local', False)
    if ra is None or rb is None:
        miss = ' 与 '.join(v for v, r in ((old, ra), (new, rb)) if r is None)
        print('\n── 资源包 lang：跳过（%s 的 lang_baseline_local.json 不在本地）' % miss)
        print('   它被 .gitignore 排除，只在跑过 build_en_baseline.py 的机器上存在。')
        print('   要看这部分，对两个版本各跑一次 build_en_baseline.py 再重跑本脚本。')
        print('\n结论：任务书 %d 条的英文变了（资源包 lang 未比对）。' % len(qchanged))
        return 0
    la, lb = ra['lang'], rb['lang']
    lchanged = sorted(k for k in set(la) & set(lb) if la[k] != lb[k])
    ladded = sorted(set(lb) - set(la))
    lgone = sorted(set(la) - set(lb))
    print('\n── 资源包 lang：新增 %d，消失 %d，改动 %d（旧 %d 键 → 新 %d 键）'
          % (len(ladded), len(lgone), len(lchanged), len(la), len(lb)))
    for k in lchanged[:40]:
        print('   ~ %s' % k)
        print('       旧 %s' % clip(la[k]))
        print('       新 %s' % clip(lb[k]))
    if len(lchanged) > 40:
        print('   …还有 %d 条改动没列（全量看 versions/db/*/lang_baseline_local.json）'
              % (len(lchanged) - 40))

    print('\n结论：任务书 %d 条、资源包 lang %d 条的英文变了。'
          % (len(qchanged), len(lchanged)))
    print('逐条判断是拼写修正还是行为、数值变了，只有后者需要在'
          ' versions/%s/quest_overrides.snbt 里分叉，前者中文不动。' % new)
    return 0        # 只报告，永远不拦构建


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__.strip().splitlines()[-1])
    sys.exit(main(sys.argv[1], sys.argv[2]))
