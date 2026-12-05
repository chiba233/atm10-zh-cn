#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""把 versions/<版本>/pack_overrides.json 叠到该版出货树的资源包上。

资源包译文按命名空间和键索引，同一个键在各整合包版本里相同，所以 src/pack 各版本通用。例外是
同一个键在两版里参数个数不同：少写参数只是漏一段文字，多写参数会让 TranslatableContents 抛
TranslatableFormatException，整行显示成未替换的模板。这时只能按版本分叉。

这是 versions/<版本>/quest_overrides.snbt 的资源包版。除了 lang 单键，还可以引用
`src/pack_overrides/<层名>/` 里的整文件覆盖：散文导览书没有可定点替换的键，上游改写正文时只能整页分叉。

这里只放例外：能在 src/pack 里一份写对的，不要写在这里，每多一条，各版本之间就多一处要分别核对的分叉。

`literal` 处理写死正文的书（见 gen_literal_books.py）。那些文件只按最新版的 jar 生成，某个文件在这一版的
jar 里字节不同时，在这里登记 jar 文件名与原件 sha1。构建这一版时按 jars.json 取这个 jar，套
src/books/literal/ 里同一份映射，替换公共树那份。仓库里只存映射，不存上游文件。

以下情况都会失败：

- 覆盖的命名空间在出货树里没有 zh_cn.json（写错了地方，这条永远不生效）
- 覆盖的值或文件与公共树完全相同（登记过期）
- 文件层不存在、为空、目标不在公共树里、两层写同一个路径
- literal 取不到 jar、原件 sha1 与登记不同、映射有一条套不上、映射里没有这个文件
- 没写 why、值不是字符串、JSON 损坏

唯一例外：公共页因与模组自带中文逐字节相同被版权检查剔除时，必须有该次构建生成的路径与 sha256 清单，
且清单与 `src/pack/` 公共源完全一致，版本层才能恢复修改后的页面。

用法:
    python3 scripts/gen_pack_overrides.py <版本> <出货树>
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DROPPED_MANIFEST = ROOT / 'build' / 'snapshots' / 'upstream_identical_dropped.json'


def dropped_public_source(rel):
    """返回经版权检查剔除且哈希仍匹配的公共源，其余情况返回 None。"""
    public = ROOT / 'src' / 'pack' / rel
    if not public.is_file() or not DROPPED_MANIFEST.is_file():
        return None
    try:
        doc = json.loads(DROPPED_MANIFEST.read_text(encoding='utf-8'))
        rec = (doc.get('files') or {}).get(rel.as_posix())
    except Exception:                                      # noqa: BLE001
        return None
    if not isinstance(rec, dict) or not re.fullmatch(r'[0-9a-f]{64}', str(rec.get('sha256', ''))):
        return None
    got = hashlib.sha256(public.read_bytes()).hexdigest()
    return public if got == rec['sha256'] else None


def literal_bytes(ver, where, rel, ent):
    """取这一版 jar 里的原件，套 src/books/literal/ 的映射，返回改写后的字节。"""
    if not isinstance(ent, dict) or not str(ent.get('why') or '').strip():
        sys.exit('❌ %s 没写 why。必须写清这一版的原件与最新版哪里不同。' % where)
    jar, want = ent.get('jar'), ent.get('sha1')
    if not isinstance(jar, str) or not jar.endswith('.jar') or '/' in jar:
        sys.exit('❌ %s 的 jar 要写这一版 jars.json 里的完整文件名。' % where)
    if not isinstance(want, str) or not re.fullmatch(r'[0-9a-f]{40}', want):
        sys.exit('❌ %s 的 sha1 不是 40 位小写十六进制。' % where)
    sys.path.insert(0, str(ROOT / 'scripts'))
    from gen_literal_books import MAPS, render                  # noqa: E402
    specs = []
    for m in sorted(MAPS.glob('*.json')):
        files = json.loads(m.read_text(encoding='utf-8')).get('files') or {}
        if rel in files:
            specs.append(files[rel])
    if len(specs) != 1:
        sys.exit('❌ %s：src/books/literal/ 里登记这个文件的映射应恰有一份，实际 %d 份。'
                 % (where, len(specs)))
    # 按 jars.json 的 fileID 下载并核对 sha256，取不到就失败，不退回公共树那份
    mods = ROOT / 'build' / 'packsrc' / ver / 'mods'
    x = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'fetch_one_jar.py'),
                        ver, jar, str(mods)])
    if x.returncode != 0:
        sys.exit('❌ %s：取不到这一版的 %s，无法按这一版的原件生成。' % (where, jar))
    try:
        with zipfile.ZipFile(mods / jar) as z:
            raw = z.read(rel)
    except (OSError, KeyError, zipfile.BadZipFile) as e:
        sys.exit('❌ %s：%s 里读不到这个文件（%s）。' % (where, jar, e))
    got = hashlib.sha1(raw).hexdigest()
    if got != want:
        sys.exit('❌ %s：%s 里这份文件的 sha1 是 %s，登记的是 %s。' % (where, jar, got, want))
    text, lost = render(raw, specs[0])
    if lost:
        sys.exit('❌ %s：%d 条映射在这一版的原件里套不上，例如 %r。'
                 % (where, len(lost), lost[0][:80]))
    return text.encode('utf-8')


def main(ver, tree):
    p = ROOT / 'versions' / ver / 'pack_overrides.json'
    if not p.is_file():
        return
    try:
        doc = json.loads(p.read_text(encoding='utf-8'))
    except Exception as e:                                       # noqa: BLE001
        sys.exit('❌ %s 解析失败：%s' % (p.relative_to(ROOT), e))
    tree = Path(tree)
    n = 0
    for ns, entries in sorted((doc.get('lang') or {}).items()):
        f = next(tree.glob('resourcepacks/*/assets/%s/lang/zh_cn.json' % ns), None)
        if f is None:
            sys.exit('❌ %s 覆盖了命名空间 %s，但出货树里没有它的 zh_cn.json，'
                     '这条覆盖永远不会生效。' % (p.relative_to(ROOT), ns))
        d = json.loads(f.read_text(encoding='utf-8'))
        for key, ent in sorted(entries.items()):
            if not isinstance(ent, dict) or not isinstance(ent.get('value'), str):
                sys.exit('❌ %s 里 %s/%s 的 value 不是字符串。'
                         % (p.relative_to(ROOT), ns, key))
            if not str(ent.get('why') or '').strip():
                sys.exit('❌ %s 里 %s/%s 没写 why。覆盖一条，必须写清这一版为什么'
                         '不能与公共树相同，下一版才能判断该不该撤掉它。'
                         % (p.relative_to(ROOT), ns, key))
            if d.get(key) == ent['value']:
                sys.exit('❌ %s 里 %s/%s 与公共树的值完全相同，这条覆盖是白写的。\n'
                         '   多半是公共树已经改成同样的写法了：去掉这一条。'
                         % (p.relative_to(ROOT), ns, key))
            d[key] = ent['value']
            n += 1
        f.write_text(json.dumps(d, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    # 散文书页没有 lang key，只能整文件分叉。先预检完所有层再写：第二层出错时，第一层已经写进树，
    # 会留下半套覆盖被后续步骤误用。
    layers = doc.get('files') or {}
    if not isinstance(layers, dict):
        sys.exit('❌ %s 的 files 不是对象。' % p.relative_to(ROOT))
    packs = sorted(x for x in (tree / 'resourcepacks').glob('*') if x.is_dir())
    planned = {}
    for name, ent in sorted(layers.items()):
        if not re.fullmatch(r'[a-z0-9][a-z0-9._-]*', name):
            sys.exit('❌ %s 的文件层名 %r 非法。只许小写字母、数字、点、横线、下划线。'
                     % (p.relative_to(ROOT), name))
        if not isinstance(ent, dict) or not str(ent.get('why') or '').strip():
            sys.exit('❌ %s 里的文件层 %s 没写 why。整页分叉必须说明版本边界。'
                     % (p.relative_to(ROOT), name))
        src = ROOT / 'src' / 'pack_overrides' / name
        files = sorted(x for x in src.rglob('*') if x.is_file()) if src.is_dir() else []
        if not files:
            sys.exit('❌ %s 登记了文件层 %s，但 %s 不存在或为空。'
                     % (p.relative_to(ROOT), name, src.relative_to(ROOT)))
        if len(packs) != 1:
            sys.exit('❌ %s 要套文件层 %s，但出货树里资源包目录应恰有一个，实际 %d 个。'
                     % (p.relative_to(ROOT), name, len(packs)))
        for source in files:
            if source.is_symlink():
                sys.exit('❌ 文件层 %s 里不许放符号链接：%s' % (name, source))
            rel = source.relative_to(src)
            if not rel.parts or rel.parts[0] not in ('assets', 'kubejs'):
                sys.exit('❌ 文件层 %s 的 %s 不在 assets/ 或 kubejs/ 下。' % (name, rel))
            if rel.parts[0] == 'kubejs':
                # kubejs/ 下是该版新增的脚本，放在出货树根目录。只许新增，不许覆盖公共树的文件。
                dest = tree / rel
                if dest.exists():
                    sys.exit('❌ %s 的文件层 %s 要新增 %s，但出货树里已经有这个文件。'
                             % (p.relative_to(ROOT), name, rel))
                if rel in planned:
                    sys.exit('❌ %s 的文件层 %s 与 %s 都写 %s，同一路径只能有一个所有者。'
                             % (p.relative_to(ROOT), name, planned[rel][0], rel))
                planned[rel] = (name, source, dest)
                continue
            dest = packs[0] / rel
            if not dest.is_file():
                public = dropped_public_source(rel)
                if public is None:
                    sys.exit('❌ %s 的文件层 %s 要覆盖 %s，但公共树里没有这个文件：'
                             '路径写错、公共层已变，或缺少版权检查生成的匹配剔除记录。'
                             % (p.relative_to(ROOT), name, rel))
                baseline = public
            else:
                baseline = dest
            if baseline.read_bytes() == source.read_bytes():
                sys.exit('❌ %s 的文件层 %s 里 %s 与公共树完全相同，这条覆盖是白写的。'
                         % (p.relative_to(ROOT), name, rel))
            if rel in planned:
                sys.exit('❌ %s 的文件层 %s 与 %s 都覆盖 %s，同一路径只能有一个所有者。'
                         % (p.relative_to(ROOT), name, planned[rel][0], rel))
            planned[rel] = (name, source, dest)
    nfiles = len(planned)

    lit = doc.get('literal') or {}
    if not isinstance(lit, dict):
        sys.exit('❌ %s 的 literal 不是对象。' % p.relative_to(ROOT))
    for rel_s, ent in sorted(lit.items()):
        where = '%s 的 literal 里 %s' % (p.relative_to(ROOT), rel_s)
        parts = Path(rel_s).parts
        if not parts or '..' in parts or rel_s.startswith('/'):
            sys.exit('❌ %s 的路径非法。' % where)
        if parts[0] == 'data':
            # data/ 只能由数据包覆盖，公共树那份在 kubejs/data（同 gen_literal_books.py）
            rel = Path('kubejs') / rel_s
            dest = tree / rel
        elif parts[0] == 'assets' and len(packs) == 1:
            rel = Path(rel_s)
            dest = packs[0] / rel
        else:
            sys.exit('❌ %s 不在 data/ 或 assets/ 下，或出货树里资源包目录不止一个。' % where)
        if not dest.is_file():
            sys.exit('❌ %s：公共树里没有这个文件，版本层不许新增。' % where)
        if rel in planned:
            sys.exit('❌ %s 与文件层 %s 写同一路径，同一路径只能有一个所有者。'
                     % (where, planned[rel][0]))
        data = literal_bytes(ver, where, rel_s, ent)
        if dest.read_bytes() == data:
            sys.exit('❌ %s 按这一版的原件套出来与公共树完全相同，这条登记是白写的。' % where)
        planned[rel] = ('literal', data, dest)
    for _, source, dest in planned.values():
        dest.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(source, bytes):
            dest.write_bytes(source)
        else:
            shutil.copyfile(source, dest)
    nlit = len(planned) - nfiles
    if n:
        # 打印覆盖了几条，否则这一版与其他版本的差别只有读代码才看得到。
        print('  按 versions/%s/pack_overrides.json 覆盖资源包译文 %d 条' % (ver, n))
    if nfiles:
        print('  按 versions/%s/pack_overrides.json 覆盖资源包文件 %d 个（%s）'
              % (ver, nfiles, '、'.join(sorted(layers))))
    if nlit:
        print('  按 versions/%s/pack_overrides.json 用这一版的 jar 重套写死正文的书 %d 个'
              % (ver, nlit))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
