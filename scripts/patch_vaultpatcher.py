#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# atm10-zh-cn — All the Mods 10 简体中文汉化补丁「绿油油版」
# Copyright (C) 2026 星野夢華 (Hoshino Yumeka)
# SPDX-License-Identifier: GPL-3.0-or-later
"""给随包分发的 VaultPatcher 打两处性能补丁：下载源码，打补丁，编译，替换进 jar。

只要有一个 dynamic 模块，VaultPatcher 就把 `DynamicReplaceUtils.__mappingString` 注入这三处
（用真实的 `Font.class` 喂 `VPMinecraftTransformer` 验证过）：

    net.minecraft.client.gui.Font#renderText(String,…)
    net.minecraft.network.chat.contents.PlainTextContents$LiteralContents#<init>(String)
    net.minecraft.network.chat.FormattedText#of(String[,Style])

裸 String 绘制与字面量 Component 构造都会经过它（Component 文本渲染可能不经过，见 gen_vaultpatcher.py
「显示层动态替换是全局开销」一节）。这个方法开头无条件调用 `Thread.getStackTrace()`，再对整张
替换表做线性 `String.equals`。GraalVM 21 上实测单次 18.3us（栈遍历 9.4us + 1085 对线性扫描
10.2us）。玩家的 spark 采样里它占 Render thread 的 3.45%~9.09%，随 HUD 模组增多而增长，
`StackTraceElement.initStackTraceElements` 曾是自身耗时第一。

补丁只做两件事，不改行为：命中之后才取调用栈，dyn 模式加一张哈希表做精确查表。实测
18,339ns → 348ns，1085 个键的命中、未命中和边界值输出摘要与官方 jar 逐字节相同（`594ab0f8…`）。

其他办法都不可行：

- `VaultPatcherConfig` 只有 `enableClassPatch` / `loadAllModules`，没有关闭 dynamic 的开关。
- `vaultpatcher/patch/` 走 NeoForge 的 `SimpleClassProcessor`，只作用于 NeoForge 类加载管线里的类，
  VaultPatcher 自己的类由它自己的 transformation service 加载。
- 删掉 dynamic 模块会丢 1085 条译文（建筑风格名 828、模组列表名 111）。
- 上游到 1.5.3-fix 为止 `DynamicReplaceUtils.java` 没有改动。

任何一步对不上就退出：

1. jar 的 sha256 必须等于 manifest 里记录的（上游换版时由人重新确认补丁是否适用）
2. 下载的每个源文件 sha256 必须一致
3. 每处 `find` 在原文里必须恰好命中一次
4. 编译产物只替换 manifest 里列出的 3 个条目，条目总数必须一致
5. 除这 3 个与新增的 `MODIFIED.txt` 外，其余条目必须逐字节不变

VaultPatcher 是 GPL-3.0，本仓库许可相同。分发修改版要保留许可、注明修改、提供对应源码：
`src/mods/vaultpatcher/*.json` 加上 manifest 里记录的 ref/sha256 就是对应源码。本脚本另在 jar
根目录写一份 `MODIFIED.txt` 说明修改内容。

用法:
    python3 scripts/patch_vaultpatcher.py <出货树>        # 一般是 build/common
"""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import BUILD, SRC                                       # noqa: E402

SPEC = SRC / 'mods' / 'vaultpatcher'
CACHE = BUILD / 'vpcache'
UA = {'User-Agent': 'atm10-zh-cn/1.0 (+https://github.com/chiba233/atm10-zh-cn)'}


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def fetch(url, want, name):
    """按 sha256 取文件，缓存在 build/vpcache/<sha256>，哈希不一致就退出。

    Maven Central 对 CI 的出口 IP 会返回 429，所以退避重试，重试后仍失败才算失败。下载的字节照样核对哈希。
    """
    CACHE.mkdir(parents=True, exist_ok=True)
    c = CACHE / want
    if c.exists() and sha256(c.read_bytes()) == want:
        return c.read_bytes()
    for i in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA),
                                        timeout=180) as r:
                data = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code not in (403, 408, 425, 429, 500, 502, 503, 504) or i == 5:
                raise
            wait = float(e.headers.get('Retry-After') or 0) or (2 ** i)
            print('  %s：HTTP %s，%.0f 秒后重试（第 %d 次）'
                  % (name, e.code, min(wait, 60), i + 1), flush=True)
            time.sleep(min(wait, 60))
        except urllib.error.URLError:
            if i == 5:
                raise
            time.sleep(2 ** i)
    got = sha256(data)
    if got != want:
        sys.exit('❌ %s 哈希对不上，不要使用这个文件\n'
                 '   期望 %s\n   实得 %s\n   地址 %s\n'
                 '   上游换了同一地址的内容，或下载被篡改。'
                 % (name, want, got, url))
    c.write_bytes(data)
    return data


def apply_edits(text, spec, name):
    """按 src/upstream 那套 {find, replace} 定点替换。命中数不为 1 就退出。"""
    for i, ed in enumerate(spec['edits']):
        find, repl = ''.join(ed['find']), ''.join(ed['replace'])
        n = text.count(find)
        if n != 1:
            sys.exit('❌ %s 第 %d 处补丁命中 %d 次（应为 1），上游这一段变了，\n'
                     '   补丁不再适用，请重新核对：\n%s'
                     % (name, i + 1, n, find[:300]))
        text = text.replace(find, repl)
    return text


def dyn_table(tree):
    """把出货树里全部 dynamic 模块展开成 [{t: 目标类, p: [[key, value], …]}, …]。

    每个 target_class 生成一条 TranslationInfo（与 `VaultPatcherModule.read` 相同），多个 target_class 共用同一份 pairs。
    """
    out = []
    for f in sorted((tree / 'vaultpatcher' / 'modules').glob('*.json')):
        d = json.loads(f.read_text(encoding='utf-8'))
        if isinstance(d, dict):
            d = [d]
        hdr = d[0] if d and 'dynamic' in d[0] else {}
        if not hdr.get('dynamic'):
            continue
        for m in d:
            if 'pairs' not in m:
                continue
            tc = m.get('target_class') or ['']
            if isinstance(tc, str):
                tc = [tc]
            pl = [[p.get('key', p.get('k', '')), p.get('value', p.get('v', ''))]
                  for p in (m['pairs'] or [])]
            for t in tc:
                out.append({'t': t, 'p': pl})
    return out


def equivalence_gate(man, tree, official, patched, work):
    """官方 jar 与补丁 jar 对同一张表的输出摘要必须逐字节相同。

    只证明改了三个 class 不够，改坏行为也只改这三个 class。这里用真实的 1085 对表，跑命中路径（从与
    target_class 同名的调用方发起）、未命中路径，以及空串、空白、未知串等边界值，把全部输出拼起来取
    sha256 比对。
    """
    table = dyn_table(tree)
    if not table:
        sys.exit('❌ 出货树里一个 dynamic 模块都没有，等价检查没有输入，'
                 '不能算通过。检查 assemble.py 是否组装了 vaultpatcher/modules/。')
    tf = work / 'dyn_table.json'
    tf.write_text(json.dumps(table, ensure_ascii=False), encoding='utf-8')

    cp = [str(CACHE / d['sha256'])
          for k, d in list(man['deps'].items()) + list(man['verify']['deps'].items())
          if not k.startswith('_')]
    for name, d in man['verify']['deps'].items():
        if not name.startswith('_'):
            fetch(d['url'], d['sha256'], name)

    digests = {}
    for tag, j in (('官方', official), ('补丁', patched)):
        out = work / ('vcls-' + tag)
        out.mkdir()
        srcs = [str(p) for p in sorted((SPEC / 'verify').rglob('*.java'))]
        r = subprocess.run(['javac', '-nowarn', '-encoding', 'UTF-8',
                            '-cp', ':'.join([str(j)] + cp), '-d', str(out)] + srcs,
                           capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('❌ 等价检查的对拍程序编译失败（%s）：\n%s\n%s' % (tag, r.stdout, r.stderr))
        r = subprocess.run(['java', '-cp', ':'.join([str(j)] + cp + [str(out)]),
                            'Verify', str(tf)], capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('❌ 等价检查的对拍程序运行失败（%s）：\n%s\n%s' % (tag, r.stdout, r.stderr))
        digests[tag] = r.stdout.strip()
        print('  等价对拍 %s jar：%s' % (tag, digests[tag]))

    if digests['官方'] != digests['补丁']:
        sys.exit('❌ 补丁改变了行为，两个 jar 的输出摘要不同：\n'
                 '   官方 %s\n   补丁 %s\n'
                 '   不能发布这个包，请核对 src/mods/vaultpatcher/*.json。'
                 % (digests['官方'], digests['补丁']))
    print('  等价检查：两个 jar 输出逐字节相同 ✅')


def main(tree):
    tree = Path(tree)
    man = json.loads((SPEC / 'manifest.json').read_text(encoding='utf-8'))

    jar = tree / man['jar']['path']
    if not jar.is_file():
        sys.exit('❌ 没有 %s，先运行 fetch_mods.py' % jar)
    got = sha256(jar.read_bytes())
    if got != man['jar']['sha256']:
        sys.exit('❌ %s 不是补丁写的那一版\n   期望 %s\n   实得 %s\n'
                 '   VaultPatcher 升级后，必须重新核对 src/mods/vaultpatcher/*.json\n'
                 '   是否仍然适用。' % (jar, man['jar']['sha256'], got))

    java = shutil.which('javac')
    if not java:
        sys.exit('❌ 找不到 javac。本步骤要编译两个 java 文件（见本脚本 docstring）。\n'
                 '   安装 JDK %d+，或者明确决定不发补丁版，不能跳过这一步：\n'
                 '   跳过会发出一个每帧多花几毫秒的 jar。'
                 % man['release']['target'])

    work = Path(tempfile.mkdtemp(prefix='vp-'))
    try:
        # 1) 拉上游源、核哈希、打补丁
        srcdir = work / 'src'
        for name, want in man['upstream']['sources'].items():
            spec = json.loads((SPEC / (name + '.json')).read_text(encoding='utf-8'))
            raw = fetch(man['upstream']['raw'] + spec['src'], want, name).decode('utf-8')
            out = srcdir / spec['src'].split('src/main/java/', 1)[1]
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(apply_edits(raw, spec, name), encoding='utf-8')
            print('  打补丁 %-26s %d 处' % (name, len(spec['edits'])))

        # 2) 拉编译依赖
        cp = [str(jar)]
        for name, d in man['deps'].items():
            if name.startswith('_'):
                continue
            fetch(d['url'], d['sha256'], name)
            cp.append(str(CACHE / d['sha256']))

        # 3) 编译
        classes = work / 'classes'
        classes.mkdir()
        cmd = ['javac', '-nowarn', '-encoding', 'UTF-8',
               '--release', str(man['release']['target']),
               '-cp', ':'.join(cp), '-d', str(classes)] + \
              [str(p) for p in sorted(srcdir.rglob('*.java'))]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit('❌ 编译失败：\n%s\n%s' % (r.stdout, r.stderr))

        # 4) 替换进 jar：保持条目顺序，时间戳固定为 1980（可复现）
        want_entries = set(man['replace_entries']['entries'])
        built = {str(p.relative_to(classes)): p.read_bytes()
                 for p in classes.rglob('*.class')}
        missing = want_entries - set(built)
        extra = set(built) - want_entries
        if missing or extra:
            sys.exit('❌ 编译产物与 manifest 对不上\n   少了: %s\n   多了: %s'
                     % (sorted(missing), sorted(extra)))

        # class 版本必须与被替换的那个一致，版本高了老 JVM 无法加载。
        # --release 写错时，只有在低版本 JDK 的构建容器上才会暴露。
        src_zip0 = zipfile.ZipFile(jar)
        with src_zip0:
            for name, data in built.items():
                a = int.from_bytes(src_zip0.read(name)[6:8], 'big')
                b = int.from_bytes(data[6:8], 'big')
                if a != b:
                    sys.exit('❌ %s 编出来是 class 版本 %d，jar 里原本是 %d\n'
                             '   manifest 的 release.target 要对齐 jar 里原有的 class 版本，'
                             '不是运行时版本。' % (name, b, a))

        note = ('本 jar 由 atm10-zh-cn 修改过（GPL-3.0 第 5 条）。\n\n'
                '基线：VaultPatcher %s（sha256 %s）\n'
                '改动：%s\n\n'
                '改动内容与理由见 src/mods/vaultpatcher/ 下的 manifest.json 与两个补丁映射，\n'
                '构建脚本 scripts/patch_vaultpatcher.py。\n'
                '仓库：https://github.com/chiba233/atm10-zh-cn\n'
                % (man['upstream']['ref'], man['jar']['sha256'],
                   '、'.join(sorted(n for n in man['upstream']['sources']))))

        src_zip = zipfile.ZipFile(jar)
        out_path = work / 'patched.jar'
        with src_zip, zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as dst:
            for info in src_zip.infolist():
                data = built.get(info.filename) or src_zip.read(info.filename)
                ni = zipfile.ZipInfo(info.filename, date_time=(1980, 1, 1, 0, 0, 0))
                ni.compress_type = info.compress_type
                ni.external_attr = info.external_attr
                dst.writestr(ni, data)
            ni = zipfile.ZipInfo('MODIFIED.txt', date_time=(1980, 1, 1, 0, 0, 0))
            dst.writestr(ni, note.encode('utf-8'))

        # 5) 检查：除这 3 个 class 与 MODIFIED.txt 外，其余条目必须逐字节不变
        a, b = zipfile.ZipFile(jar), zipfile.ZipFile(out_path)
        with a, b:
            na, nb = {i.filename for i in a.infolist()}, {i.filename for i in b.infolist()}
            if nb - na != {'MODIFIED.txt'} or na - nb:
                sys.exit('❌ jar 条目集合变了：新增 %s，删除 %s'
                         % (sorted(nb - na - {'MODIFIED.txt'}), sorted(na - nb)))
            changed = {n for n in na if a.read(n) != b.read(n)}
            if changed != want_entries:
                sys.exit('❌ 变动的条目不是预期的那三个\n   实际变动: %s\n   预期: %s'
                         % (sorted(changed), sorted(want_entries)))
            total = man['replace_entries']['total_entries']
            if len(na) != total:
                sys.exit('❌ jar 条目数 %d ≠ manifest 记的 %d' % (len(na), total))

        # 6) 等价检查：用本包真实的替换表，两个 jar 各跑一遍，输出摘要必须相同
        equivalence_gate(man, tree, jar, out_path, work)

        shutil.move(str(out_path), str(jar))
        print('  已替换 %d 个 class + 写入 MODIFIED.txt，其余 %d 个条目逐字节未动'
              % (len(want_entries), len(na) - len(want_entries)))
        print('VaultPatcher 性能补丁：完成')
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
