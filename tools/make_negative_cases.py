"""由正常样例派生坏数据，用于演示 CLI 的异常拦截能力。

产出两类：
    坏 .ioc       —— 测解析层
    坏映射表 JSON —— 测映射层加载期断言

用法：
    python tools/make_negative_cases.py            # 生成到 out/negative/
    python tools/make_negative_cases.py --print    # 只打印不落盘

每份坏样例只改动一处，位置在 EXPECTED / BAD_PINMAPS 里写明预期报错关键字，便于对账。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "samples" / "s3_spi_key.ioc"
PINMAP = ROOT / "data" / "pinmap_f103c8t6_lqfp48.json"
OUTDIR = ROOT / "out" / "negative"

#: 坏 .ioc：文件名 -> (说明, 改法, 预期报错里应出现的关键字)
EXPECTED = {
    "n1_version.ioc": ("File.Version 不是 6，是 CubeMX 3.x 的老格式", "File.Version=4", "File.Version"),
    "n2_truncated.ioc": ("Mcu.PinNb 写 20 但实际只有 11 条，模拟文件被截断", "Mcu.PinNb=20", "截断"),
    "n3_wrong_chip.ioc": ("芯片型号换成 RCT6，映射表里没有这颗", "Mcu.CPN=STM32F103RCT6", "STM32F103RCT6"),
    "n4_wrong_package.ioc": ("封装换成 LQFP64，映射表只覆盖 LQFP48", "Mcu.Package=LQFP64", "LQFP64"),
    "n5_ghost_pin.ioc": ("配了 PA20，但 F103C8 的 LQFP48 上没有这个脚", "PB0", "PA20"),
    "n6_bad_signal.ioc": ("PA5 配 SPI2_SCK，PA5 的复用表里没有这个信号", "PA5.Signal=SPI2_SCK", "SPI2_SCK"),
}

#: 坏映射表：文件名 -> (说明, 改哪个脚, 改哪个字段, 改成什么, 预期报错关键字)
BAD_PINMAPS = {
    "pinmap_dup_pin.json": ("PA5 脚号改成 16，与 PA6 撞号", "PA5", "symbol_pin", 16, "同时占用"),
    "pinmap_out_of_range.json": ("PA0 脚号改成 99，超出 1–48", "PA0", "symbol_pin", 99, "超出"),
    "pinmap_bad_kind.json": ("PA1 的 kind 写成乱值", "PA1", "kind", "analog_ish", "不合法"),
}


def build(name: str):
    """按 EXPECTED 里的改法生成一份坏样例文本。"""
    text = BASE.read_text(encoding="utf-8")

    if name == "n1_version.ioc":
        return text.replace("File.Version=6", "File.Version=4", 1)

    if name == "n2_truncated.ioc":
        return text.replace("Mcu.PinNb=11", "Mcu.PinNb=20", 1)

    if name == "n3_wrong_chip.ioc":
        out = text.replace("Mcu.CPN=STM32F103C8T6", "Mcu.CPN=STM32F103RCT6", 1)
        return out.replace("Mcu.Package=LQFP48", "Mcu.Package=LQFP64", 1)

    if name == "n4_wrong_package.ioc":
        return text.replace("Mcu.Package=LQFP48", "Mcu.Package=LQFP64", 1)

    if name == "n5_ghost_pin.ioc":
        # PB0 是真实脚，PA20 不是；只改信号块与引脚列表，保留其余不改
        out = text.replace("Mcu.Pin6=PB0", "Mcu.Pin6=PA20", 1)
        out = out.replace("PB0.GPIOParameters", "PA20.GPIOParameters")
        out = out.replace("PB0.GPIO_Label", "PA20.GPIO_Label")
        out = out.replace("PB0.GPIO_PuPd", "PA20.GPIO_PuPd")
        out = out.replace("PB0.PinState", "PA20.PinState")
        out = out.replace("PB0.Signal", "PA20.Signal")
        return out

    if name == "n6_bad_signal.ioc":
        return text.replace("PA5.Signal=SPI1_SCK", "PA5.Signal=SPI2_SCK", 1)

    raise KeyError(name)


def main() -> int:
    """生成全部坏样例，返回进程退出码。"""
    parser = argparse.ArgumentParser(description="派生坏 .ioc 用例")
    parser.add_argument("--print", action="store_true", help="只打印统计，不落盘")
    args = parser.parse_args()

    if args.print:
        for name, (desc, how, expect) in EXPECTED.items():
            print("{0:<22} {1:<28} 预期报错含: {2}".format(name, how, expect))
        for name, (desc, pin, fieldname, value, expect) in BAD_PINMAPS.items():
            print("{0:<28} {1:<24} 预期报错含: {2}".format(name, "{0}.{1}={2}".format(pin, fieldname, value), expect))
        return 0

    OUTDIR.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name, (desc, how, expect) in EXPECTED.items():
        target = OUTDIR / name
        target.write_text(build(name), encoding="utf-8", newline="\n")
        manifest[name] = {"类别": ".ioc", "说明": desc, "改法": how, "预期报错关键字": expect}
        print("写入 {0} ({1} 字节)".format(target, target.stat().st_size))

    base = json.loads(PINMAP.read_text(encoding="utf-8"))
    for name, (desc, pin, fieldname, value, expect) in BAD_PINMAPS.items():
        data = json.loads(json.dumps(base))
        for item in data["pins"]:
            if item["name"] == pin:
                item[fieldname] = value
                break
        else:
            raise KeyError("{0} 里没有脚 {1}".format(PINMAP, pin))
        target = OUTDIR / name
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8", newline="\n")
        manifest[name] = {"类别": "pinmap", "说明": desc,
                          "改法": "{0}.{1}={2}".format(pin, fieldname, value),
                          "预期报错关键字": expect}
        print("写入 {0} ({1} 字节)".format(target, target.stat().st_size))

    (OUTDIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print("清单 {0}".format(OUTDIR / "manifest.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
