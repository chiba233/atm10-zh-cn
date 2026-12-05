#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""补上任务书引用了、整合包里却没有的章节配图。

ATM10 8.0 把机械动力章节的任务连线改成「传动杆」贴图，引用
`atm:textures/questpics/create/create_shaft.png` 共 27 处，而 7.0/7.1/7.2/7.3/8.0 的
`questpics/create/` 里只有 11 张，没有这张，干净的 8.0 实例和 create 系 jar 里也没有。缺失纹理显示成
品红黑格，整章连线一片花（不装本包也一样，7.0–7.3 不受影响）。ATM 在 8.1 里自带了这张图
（27 处引用不变），7.0–8.0 的官方文件里仍然没有。

所以照常画进版本中立的出货树，再由 `--prune` 在组装每一版出货树时按该版官方文件剔除：8.1 用 ATM
自己的贴图，7.0–8.0 用本包画的。每个在册版本的上游都有这张图之后，本脚本会失败并要求删掉这一条。
资源包在 KubeJS 之后加载（见 gen_quest_banners.py 顶部），同路径放一张就生效。

自己画，不复制：仓库不放上游字节（见 CONTRIBUTING「版权红线」），何况上游没有这张。画成 7.3 里
细连线的样子，玩家在旧版看惯了。形状按章节里的实际用法定：27 处引用的宽高比集中在 4:1，另有
±45° / ±60° / 70° / 90° 旋转，所以画成横向、上下对称、两端齐平（旋转拼接时看不出接缝）。

同时检查该版本章节引用的每一张 questpic 是否都存在，缺了又不在本脚本表里的就失败，上游再丢图时
下一次构建就能发现。

用法:
    python3 scripts/gen_missing_questpics.py
    ATM_PACK_ROOT=<整合包目录> python3 scripts/gen_missing_questpics.py
    python3 scripts/gen_missing_questpics.py --prune build/packsrc/8.1 build/v/8.1
"""
import os
import re
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:                                      # noqa: BLE001
    # `--prune` 不画图，不依赖 Pillow：它在组装每一版出货树时运行，反例测试也要单独运行它。
    # 画图的路径仍在动手前检查 Pillow。
    Image = ImageDraw = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import BUILD, PACK, ROOT                      # noqa: E402

OUT = PACK / 'assets' / 'atm' / 'textures' / 'questpics'
INST = Path(os.environ.get(
    'ATM_PACK_ROOT',
    '/Users/yumeka/Documents/minecraft/.minecraft/versions/All the Mods 10'))
SRC = INST / 'kubejs' / 'assets' / 'atm' / 'textures' / 'questpics'
CHAPTERS = INST / 'config' / 'ftbquests' / 'quests' / 'chapters'

# 7.3 里那条连线显示出的淡灰粉。FTB Quests 的 dependency.png 是纯白、由代码染色，
# 照它的像素画只会得到白条，所以取显示后的颜色。
LINE = (198, 184, 184, 255)
EDGE = (150, 139, 139, 255)


def draw_link(w=512, h=128):
    """一段横向连线：两端齐平，便于按任意角度旋转后首尾相接。"""
    if Image is None:
        sys.exit('需要 Pillow：python3 -m pip install Pillow')
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    half = max(3, h // 12)                 # 线宽约为图高的 1/6
    mid = h // 2
    d.rectangle([0, mid - half, w - 1, mid + half], fill=LINE)
    d.rectangle([0, mid - half, w - 1, mid - half + 1], fill=EDGE)
    d.rectangle([0, mid + half - 1, w - 1, mid + half], fill=EDGE)
    return im


# 缺哪张、画成什么样。加一项就是加一行。
MISSING = {
    'create/create_shaft.png': draw_link,
}


def declared_versions():
    """构建目标由目录决定（见 versions/README.md），这里不另抄一份清单。"""
    return sorted(p.name for p in (ROOT / 'versions').glob('[0-9]*') if p.is_dir())


def referenced():
    """该版本的章节文件里每个 questpic 引用了几次（路径 → 次数）。"""
    if not CHAPTERS.is_dir():
        sys.exit('❌ 找不到章节目录 %s（本脚本要对着整合包实例跑）' % CHAPTERS)
    out = {}
    for p in sorted(CHAPTERS.glob('*.snbt')):
        for m in re.findall(r'questpics/([a-z0-9_/-]+\.png)',
                            p.read_text(encoding='utf-8')):
            out[m] = out.get(m, 0) + 1
    return out


def on_disk(root=None):
    """上游实际有的图，按小写路径索引。`root` 是某一版的官方文件目录。

    章节里的引用都是小写（资源路径必须小写），上游的目录名不一定：ATM 把现代工业化的三张图放在
    `ModernIndustrialization/` 下，章节写的是 `modernindustrialization/`。Windows / macOS 的文件系统
    不区分大小写，这三张照常显示，Linux 上找不到。这是上游 7.0 起就有的问题，不让构建失败：
    要判断的是引用有没有对应的图，这里有，只是大小写不一致。
    """
    src = SRC if root is None else (
        Path(root) / 'kubejs' / 'assets' / 'atm' / 'textures' / 'questpics')
    got = {}
    if src.is_dir():
        for p in src.rglob('*.png'):
            got[str(p.relative_to(src)).replace(os.sep, '/').lower()] = p
    return got


def prune(uproot, tree):
    """这一版的上游已有这张图时，从该版资源包里剔除本包画的那张。

    缺图按版本判断：ATM 在 8.1 里补上了 create_shaft.png，7.0–8.0 的官方文件里仍然没有。画进版本中立的
    build/common 是为了老版本，发到 8.1 就会覆盖上游的图，所以组装每版出货树时按该版官方文件剔除一次。

    取不到该版官方文件必须失败：那时不知道上游有没有这张图，按「没有」处理会静默覆盖上游。
    """
    up = Path(uproot)
    if not (up / 'kubejs').is_dir():
        sys.exit('❌ 取不到 %s 的官方文件（%s），判不了上游有没有这几张图。'
                 % (up.name, up))
    got = on_disk(up)
    dst = Path(tree) / 'resourcepacks' / PACK.name / 'assets' / 'atm' / 'textures' / 'questpics'
    for rel in sorted(MISSING):
        if rel not in got:
            continue
        t = dst / rel
        if t.is_file():
            t.unlink()
            print('  剔掉 %s：这一版上游自己有（%s）' % (rel, got[rel].name))
        else:
            print('  %s：这一版上游自己有，我们本来也没画进去' % rel)


def main():
    used = referenced()
    got = on_disk()
    for rel, fn in sorted(MISSING.items()):
        # 上游补回了这张图，但不一定每个版本都有。照常画进版本中立的 build/common（老版本要用），
        # 发到已有这张图的版本时由 prune() 逐版剔除。
        stale = sorted(v for v in declared_versions()
                       if rel in on_disk(BUILD / 'packsrc' / v))
        if rel in got:
            print('  ⚠️ %s：ATM10 %s 的上游自己有了（%s），组该版出货树时会剔掉我们这张'
                  % (rel, INST.name, got[rel].name))
        if stale and len(stale) == len(declared_versions()):
            # 每个在册版本的上游都有这张图了，这一条应该删除，继续画只会覆盖上游。
            sys.exit('❌ %s 在册的 %s 个版本上游全都有了，去掉 MISSING 里的这一条。'
                     % (rel, len(stale)))
        t = OUT / rel
        t.parent.mkdir(parents=True, exist_ok=True)
        fn().save(t)
        print('  现画 %s（本版章节引用 %d 处）' % (rel, used.get(rel, 0)))
    # 上游有这张图，只是目录名大小写与引用不一致。打印出来，不失败。
    odd = sorted(u for u in used
                 if u in got
                 and str(got[u].relative_to(SRC)).replace(os.sep, '/') != u)
    for u in odd:
        print('  ⚠️ %s 上游实际叫 %s，只有大小写不同（Linux 上找不到，'
              '这是上游的老毛病，我们不改）'
              % (u, str(got[u].relative_to(SRC)).replace(os.sep, '/')))
    lost = sorted(u for u in used if u not in got and u not in MISSING)
    if lost:
        sys.exit('❌ 章节引用了这些配图，整合包里没有、本脚本也没画：\n   %s\n'
                 '   上游又丢图了。补进 MISSING，或者去问上游，别让它这样发出去。'
                 % '\n   '.join(lost))
    print('✅ 缺图补齐：本版章节引用的 %d 张配图全部拿得到' % len(used))


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--prune':
        if len(sys.argv) != 4:
            sys.exit('用法: %s --prune <该版官方文件目录> <该版出货树>' % sys.argv[0])
        prune(sys.argv[2], sys.argv[3])
    else:
        main()
