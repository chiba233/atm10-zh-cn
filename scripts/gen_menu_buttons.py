#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""主菜单按钮图上的中文文字生成器。

ATM 的主菜单按钮把文字画在 PNG 里（996×234，FancyMenu 直接贴图），语言文件处理不了，只能重绘：
擦掉文字区，写上中文。擦除矩形是常量，所以脚本可以重复运行，不会越擦越多。不要改成先检测已有
文字再擦：那样每运行一次都会多擦掉一点边缘。

常量对 14 张图逐像素量过：
- 文字区 x[280..900] y[50..143] 内只有文字，矩形外一圈是纯背景色。左边的圆形图标止于 x≈250，
  下划线从 y≈146 起（akliz 是 153），都不在矩形内。
- 该区域背景是纯色（灰态 #DFE0E1 / 高亮态 #CECFD1），直接填色即可擦除。
- 文字是实心单色，区域内最深的像素就是该图的文字色（模组为橙、Akliz 为红，其余近黑）。

字高 49px、常规字重在游戏内显示偏小偏淡，所以用 Hiragino Sans GB W6、字高 62px。
底边锚在 y=132（与下划线的间距不变）。水平方向统一居中于
下划线（x[236..888] 的中点 562），让 2 字与 4~5 字的标签中心对齐。

用法:
    python3 scripts/gen_menu_buttons.py            # 重新生成 14 张
    python3 scripts/gen_menu_buttons.py --check    # 只校验尺寸和是否越界，不写文件
"""
import os
import shutil
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    sys.exit('需要 Pillow：python3 -m pip install Pillow')

from paths import COMMON
ROOT = Path(__file__).resolve().parent.parent
ASSETS = COMMON / 'config' / 'fancymenu' / 'assets'
# 按钮图在原图上重绘：擦掉文字区再写中文，所以要先有整合包的原图。
# 成品不入 git（见 .gitignore），运行前从整合包复制一份干净的原图。
PACK = Path(os.environ.get(
    'ATM_PACK_ROOT',
    '/Users/yumeka/Documents/minecraft/.minecraft/versions/All the Mods 10'))



def save_png(im, path):
    """确定性写 PNG：参数一律显式给出。

    Pillow 的默认压缩级别和 optimize 策略随版本变，同样的图会写出不同字节。显式固定后，
    字节只取决于 toolchain.lock.json 里固定的 Pillow wheel（自带 freetype）。
    """
    im.save(path, format='PNG', optimize=False, compress_level=9)

def ensure_sources():
    src = PACK / 'config' / 'fancymenu' / 'assets'
    if not src.is_dir():
        sys.exit('❌ 找不到整合包的按钮原图: %s\n'
                 '   请设 ATM_PACK_ROOT 指向整合包（或其 overrides 目录）' % src)
    ASSETS.mkdir(parents=True, exist_ok=True)
    n = 0
    for stem in list(BUTTONS) + BASE_STEMS:
        for variant in ('color', 'gray'):
            f = '%s_%s.png' % (stem, variant)
            if (src / f).exists():
                shutil.copy2(src / f, ASSETS / f)
                n += 1
    print('  已从整合包取回 %d 张按钮原图' % n)

# 字体按顺序取第一个存在的，都用中粗一档。首选 assets-src/fonts/bold.otf（思源黑体 Bold，OFL，
# 由 scripts/fetch_fonts.sh 下载），Linux 上的 CI 也能生成逐字节相同的结果。macOS 自带字体只在
# 没有下载字体时使用。
FONT_CANDIDATES = [
    (str(ROOT / 'assets-src' / 'fonts' / 'bold.otf'), 0),
    (str(ROOT / 'assets-src' / 'fonts' / 'bold.ttf'), 0),
    ('/System/Library/Fonts/Hiragino Sans GB.ttc', 2),   # 冬青黑体简体中文 W6
    ('/System/Library/Fonts/STHeiti Medium.ttc', 1),     # 黑体-简 Medium
    ('/System/Library/Fonts/PingFang.ttc', 4),           # 苹方-简 Medium（部分系统才有）
]
FONT, FONT_INDEX = next(((f, i) for f, i in FONT_CANDIDATES if Path(f).exists()),
                        (None, 0))
if FONT is None:
    sys.exit('找不到可用的中文字体，候选：%s' % [f for f, _ in FONT_CANDIDATES])
TARGET_H = 62             # 目标字高（原 49）
SS = 4                    # 超采样倍数，保证描边和原图一样顺滑

# 擦除矩形（常量，见模块 docstring）：其内只有文字，其外是纯背景
BOX = (280, 50, 900, 143)
BASELINE_BOTTOM = 132     # 文字底边锚点，保持与下划线的间距不变
CENTER_X = 562            # 下划线 x[236..888] 的中点，所有按钮统一居中于此

BUTTONS = {
    'singleplayer': '单人游戏',
    'multiplayer':  '多人游戏',
    'options':      '选项',
    'exit':         '退出',
    'mods':         '模组',
    'language':     '语言',
    'akliz':        '租用服务器',
}
# GitHub / Reddit / Discord 等品牌按钮保持英文，不在此列

# 本包加的两个按钮（首页最下方）：整合包里没有原图，用 ATM 的 GitHub 按钮当底图。左边的 GitHub
# 图标与这两个按钮的跳转目标一致，视觉也与首页其余按钮一致。只擦文字区，图标保留。
NEW_BUTTONS = {
    'hanhua_home':   ('github', '汉化包主页'),
    'hanhua_issues': ('github', '问题反馈'),
}
BASE_STEMS = sorted({b for b, _ in NEW_BUTTONS.values()})


def text_color(im):
    """区域内最深的实心像素 = 该图的文字色（模组橙 / Akliz 红 / 其余近黑）"""
    px = im.load()
    best, col = 10 ** 9, None
    for y in range(BOX[1], BOX[3] + 1):
        for x in range(BOX[0], BOX[2] + 1):
            r, g, b, a = px[x, y]
            if a > 200 and r + g + b < best:
                best, col = r + g + b, (r, g, b, 255)
    return col


def render(word, color, target_h=TARGET_H):
    """把词渲染成一张紧贴文字的 RGBA 图（超采样后缩回）

    target_h 缺省是主菜单按钮的字高。gen_mod_textures.py 拿它按各自原图的字高复用。
    """
    # 先按目标字高反推字号：CJK 字面高度约为字号的 0.86
    size = int(round(target_h / 0.86))
    for _ in range(8):                       # 迭代校正到刚好 TARGET_H
        f = ImageFont.truetype(FONT, size * SS, index=FONT_INDEX)
        tmp = Image.new('RGBA', (size * SS * (len(word) + 2), size * SS * 3), (0, 0, 0, 0))
        ImageDraw.Draw(tmp).text((size * SS, size * SS), word, font=f, fill=color)
        bb = tmp.getbbox()
        h = (bb[3] - bb[1]) / SS
        if abs(h - target_h) < 0.6:
            break
        size = max(1, int(round(size * target_h / h)))
    glyph = tmp.crop(bb)
    return glyph.resize((max(1, round(glyph.width / SS)), max(1, round(glyph.height / SS))),
                        Image.LANCZOS)


def main(check_only=False):
    if not check_only:
        ensure_sources()
    n = 0
    for stem, word in sorted(BUTTONS.items()):
        for variant in ('color', 'gray'):
            p = ASSETS / f'{stem}_{variant}.png'
            if not p.exists():
                print(f'  跳过（不存在）: {p.name}')
                continue
            im = Image.open(p).convert('RGBA')
            bg = im.getpixel((930, 60))           # 文字区右侧空白，纯背景
            col = text_color(im)
            glyph = render(word, col)
            x = int(round(CENTER_X - glyph.width / 2))
            y = BASELINE_BOTTOM - glyph.height + 1
            if x < BOX[0] or x + glyph.width > BOX[2] or y < BOX[1]:
                sys.exit(f'❌ {p.name}: 文字 x[{x}..{x + glyph.width}] y[{y}..] 越出擦除矩形 {BOX}')
            if not check_only:
                ImageDraw.Draw(im).rectangle(BOX, fill=bg)
                im.alpha_composite(glyph, (x, y))
                save_png(im, p)
            print('  %-24s %s  字高=%d 宽=%d  x[%d..%d] y[%d..%d] 色=%s'
                  % (p.name, word, glyph.height, glyph.width,
                     x, x + glyph.width, y, y + glyph.height, col[:3]))
            n += 1
    for stem, (base, word) in sorted(NEW_BUTTONS.items()):
        for variant in ('color', 'gray'):
            src = ASSETS / f'{base}_{variant}.png'
            if not src.exists():
                sys.exit(f'❌ 缺底稿 {src.name}（本包新增按钮拿它重绘）')
            im = Image.open(src).convert('RGBA')
            bg = im.getpixel((930, 60))
            col = text_color(im)
            glyph = render(word, col)
            x = int(round(CENTER_X - glyph.width / 2))
            y = BASELINE_BOTTOM - glyph.height + 1
            if x < BOX[0] or x + glyph.width > BOX[2] or y < BOX[1]:
                sys.exit(f'❌ {stem}_{variant}: 文字越出擦除矩形 {BOX}')
            if not check_only:
                ImageDraw.Draw(im).rectangle(BOX, fill=bg)
                im.alpha_composite(glyph, (x, y))
                save_png(im, ASSETS / f'{stem}_{variant}.png')
            print('  %-24s %s  字高=%d 宽=%d  （底稿 %s_%s）'
                  % (f'{stem}_{variant}.png', word, glyph.height, glyph.width, base, variant))
            n += 1
    print(('校验通过' if check_only else '已生成') + f' {n} 张')


if __name__ == '__main__':
    main(check_only='--check' in sys.argv)
