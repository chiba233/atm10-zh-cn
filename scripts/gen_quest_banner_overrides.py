#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""把版本专属的汉化字样贴回该版任务书横幅。"""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re

from PIL import Image

from paths import PACK_NAME, ROOT


PICTURES = Path("assets/atm/textures/questpics")


def build(upstream, tree, artwork):
    manifest = artwork / "manifest.json"
    if not artwork.is_dir():
        return 0

    entries = json.loads(manifest.read_text(encoding="utf-8"))
    rendered = {}
    for name, entry in entries.items():
        rel = PurePosixPath(name)
        if not re.fullmatch(r"[a-z0-9_/-]+\.png", name) or rel.is_absolute():
            raise ValueError(f"横幅路径无效 {name}")
        src = (upstream / "kubejs" / PICTURES / rel).read_bytes()
        if sha256(src).hexdigest() != entry["source_sha256"]:
            raise ValueError(f"横幅原图已变更 {name}")

        with Image.open(BytesIO(src)) as original, Image.open(artwork / rel) as crop:
            canvas = original.convert("RGBA")
            x, y = entry["offset"]
            if crop.mode != "RGBA" or x < 0 or y < 0 or x + crop.width > canvas.width or y + crop.height > canvas.height:
                raise ValueError(f"横幅字样超出原图或色彩格式不符 {name}")
            canvas.paste(crop, (x, y))
        if sha256(canvas.tobytes()).hexdigest() != entry["rgba_sha256"]:
            raise ValueError(f"横幅合成像素与核对稿不符 {name}")
        with BytesIO() as out:
            canvas.save(out, format="PNG", optimize=False, compress_level=9)
            rendered[rel] = out.getvalue()

    for name, contents in rendered.items():
        target = tree / "resourcepacks" / PACK_NAME / PICTURES / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents)
    return len(rendered)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("tree", type=Path)
    parser.add_argument("version")
    args = parser.parse_args()
    count = build(args.upstream, args.tree, ROOT / "assets-src/quest-banners" / args.version)
    if count:
        print(f"已合成 {args.version} 任务书横幅 {count} 张")
