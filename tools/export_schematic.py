"""把已生成的 eprj3 工程导出成图片，用于人眼查看或贴进文档。

为什么要单独一个工具：`python -m cubebridge minimal` 只管生成与网表对账，
不看图。真正要"看效果"时得走导出，而导出有三个必须踩对的地方（都实测过）：
    1. 用 `open --path <eprj3 文件>` 挂工程，不能用 `open` 起空编辑器；
    2. 工程树要几秒才加载，立刻取页会拿到空数组，必须先轮询就绪；
    3. 没有激活任何文档时 getExportDocumentFile 会一直挂着，必须先 openDocument。
这三条踩不对，症状都是"卡住不动"，看不出是哪里错。

用法：
    python tools/export_schematic.py --project "...\\CubeBridge 最小系统-v4.eprj3" --out out/render
    python tools/export_schematic.py --project ... --type SVG --width 3000 --height 2120
"""

import argparse
import base64
import io
import json
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cubebridge.eda_cli import EdaCli
from cubebridge.errors import CubebridgeError

JS_EXPORT = """
const a = __CLI__.args;

const info = await eda.dmt_Project.getCurrentProjectInfo();
let state = null;
for (let i = 0; i < 60; i++) {
    state = await eda.dmt_Project.getReadyState();
    if (JSON.stringify(state).indexOf("ready") >= 0) break;
    await new Promise(function (r) { setTimeout(r, 500); });
}

// 就绪不等于页已可读：实测出现过 state=ready 但取页仍为空的竞态，
// 所以要反复取，直到拿到非空列表。
let pages = [];
for (let i = 0; i < 60; i++) {
    pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
    if (pages && pages.length) break;
    await new Promise(function (r) { setTimeout(r, 500); });
}
if (!pages || !pages.length) {
    throw new Error("工程里没有图页；工程=" + JSON.stringify(info) + " 状态=" + JSON.stringify(state));
}

let active = null;
for (const p of pages) {
    const tab = await eda.dmt_EditorControl.openDocument(p.uuid);
    await eda.dmt_EditorControl.waitForDocumentReady(tab);
    const comps = await eda.sch_PrimitiveComponent.getAll();
    if (!active && comps && comps.length > 0) {
        active = { uuid: p.uuid, name: p.name, components: comps.length };
    }
}
await eda.sch_Document.waitForAllDocsConsistent();
if (!active) throw new Error("所有图页都是空的");

const type = a.type || "PNG";
const file = await eda.sch_ManufactureData.getExportDocumentFile(
    a.title, type,
    type === "PNG"
        ? { theme: "Black on White", lineWidth: "Always 1px", resolution: { width: a.width, height: a.height } }
        : undefined,
    a.scope || "All Schematic");

const buf = await file.arrayBuffer();
const bytes = new Uint8Array(buf);
let bin = "";
const CHUNK = 8192;
for (let i = 0; i < bytes.length; i += CHUNK) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, Math.min(i + CHUNK, bytes.length)));
}

return { fileName: file.name, size: file.size, pageCount: pages.length, active: active, base64: btoa(bin) };
"""


def parse_args():
    """命令行参数。"""
    parser = argparse.ArgumentParser(description="导出 eprj3 工程的原理图图片")
    parser.add_argument("--project", required=True, help=".eprj3 索引文件路径（不是文件夹）")
    parser.add_argument("--out", default="out/render", help="输出目录")
    parser.add_argument("--type", default="PNG", choices=("PNG", "SVG", "PDF"), help="导出格式")
    parser.add_argument("--width", type=int, default=3000, help="PNG 宽度；超过 3000 会明显变慢甚至超时")
    parser.add_argument("--height", type=int, default=2120, help="PNG 高度")
    parser.add_argument("--scale", type=float, default=1.0, help="导出后按比例缩放（1.0 不缩放）")
    parser.add_argument("--eda", default=None, help="lceda-pro.exe 路径")
    parser.add_argument("--timeout", type=int, default=150000, help="单条命令超时毫秒")
    return parser.parse_args()


def save_export(raw: bytes, outdir: Path, title: str, scale: float) -> list:
    """把导出字节落到目录，多页时自动解 zip；只保留内容最多的那一页为主图。

    返回落盘的文件路径列表，第一个是主图。
    """
    outdir.mkdir(parents=True, exist_ok=True)
    if raw[:2] != b"PK":
        target = outdir / "{0}.{1}".format(title, "svg" if raw[:5] == b"<?xml" or b"<svg" in raw[:200] else "png")
        target.write_bytes(raw)
        return [target]

    archive = zipfile.ZipFile(io.BytesIO(raw))
    saved = []
    for name in archive.namelist():
        if name.endswith("/"):
            continue
        data = archive.read(name)
        target = outdir / "{0}_{1}".format(title, Path(name).name)
        target.write_bytes(data)
        saved.append(target)

    # 多页时按体积排序：空页明显更小，最大的就是有内容的页
    saved.sort(key=lambda p: p.stat().st_size, reverse=True)
    return saved


def main() -> int:
    """导出并打印结果。"""
    args = parse_args()
    project = Path(args.project)
    cli = EdaCli(exe_path=args.eda, timeout_ms=args.timeout)
    try:
        cli.open_path(project)
        time.sleep(5)  # 工程树加载需要几秒，省掉会取到空页
        payload = {
            "title": project.stem,
            "type": args.type,
            "width": args.width,
            "height": args.height,
            "scope": "All Schematic",
        }
        value = cli.invoke(JS_EXPORT, payload, timeout_ms=args.timeout)
    finally:
        cli.cleanup()
        cli.stop()

    raw = base64.b64decode(value["base64"])
    saved = save_export(raw, Path(args.out), project.stem, args.scale)

    print("工程 {0}".format(project))
    print("图页 {0} 张，内容页 {1}（{2} 个图元）"
          .format(value["pageCount"], value["active"]["name"], value["active"]["components"]))
    print("导出 {0}，共 {1} 字节".format(value["fileName"], value["size"]))
    for index, item in enumerate(saved):
        mark = "主图" if index == 0 else "    "
        print("  {0} {1}  {2} 字节".format(mark, item, item.stat().st_size))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CubebridgeError as exc:
        print("失败：{0}".format(exc), file=sys.stderr)
        raise SystemExit(2)
