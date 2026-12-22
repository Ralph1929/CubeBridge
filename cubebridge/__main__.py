"""命令行入口：python -m cubebridge <parse|check> <ioc> [--pinmap 路径] [--json]

退出码：0 全部通过；1 存在 error 级问题；2 参数或文件错误。
"""

import argparse
import json
import sys
import time
from pathlib import Path

from .errors import CubebridgeError
from .ioc_parser import parse_ioc
from .pinmap import PinMap

DEFAULT_PINMAP = Path(__file__).resolve().parent.parent / "data" / "pinmap_f103c8t6_lqfp48.json"
DEFAULT_PARTS = Path(__file__).resolve().parent.parent / "data" / "parts_f103c8t6.json"


def _print_issues(issues) -> None:
    """按级别打印诊断，error 在前。"""
    for item in sorted(issues, key=lambda x: (x.level != "error", x.code)):
        pin = " [{0}]".format(item.pin) if item.pin else ""
        print("{0:<7} {1:<24}{2} {3}".format(item.level.upper(), item.code, pin, item.message))


def cmd_parse(args) -> int:
    """只解析，不查映射表。"""
    contract, issues = parse_ioc(args.ioc)
    if args.json:
        print(json.dumps(contract.to_dict(), ensure_ascii=False, indent=2))
    if issues:
        _print_issues(issues)
    errors = [item for item in issues if item.level == "error"]
    if not args.json:
        print("芯片 {0} / 封装 {1} / CubeMX {2} / 脚位 {3} 个，其中已配信号 {4} 个"
              .format(contract.mcu_cpn, contract.package, contract.cubemx_version,
                      len(contract.pins), len(contract.configured_pins())))
    return 1 if errors else 0


def cmd_check(args) -> int:
    """解析 + 三重映射断言，任一不过即失败。"""
    contract, issues = parse_ioc(args.ioc)
    pinmap = PinMap.load(args.pinmap)
    issues = list(issues) + pinmap.check(contract)

    bindings = []
    errors = [item for item in issues if item.level == "error"]
    if not errors:
        bindings = pinmap.resolve(contract)

    if args.json:
        print(json.dumps({"bindings": [item.to_dict() for item in bindings],
                          "issues": [item.to_dict() for item in issues]},
                         ensure_ascii=False, indent=2))
    else:
        for item in bindings:
            print("脚 {0:>2}  {1:<6} {2}".format(item.symbol_pin, item.name, item.signal))
        if issues:
            print("-" * 48)
            _print_issues(issues)
        print("映射结果：{0}，问题 {1} 条（error {2}）"
              .format("通过" if not errors else "失败", len(issues), len(errors)))
    return 1 if errors else 0


def cmd_advice(args) -> int:
    """根据 .ioc 契约动态生成 CubeMX 配置优化提示。"""
    from .advice import generate_advice

    contract, issues = parse_ioc(args.ioc)
    errors = [item for item in issues if item.level == "error"]
    if errors:
        _print_issues(errors)
        return 1

    result = generate_advice(contract)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("来源 .ioc：{0}".format(result["source"]))
        print("芯片 {0} / 封装 {1}，共 {2} 条建议\n".format(
            result["mcu"], result["package"], result["count"]))
        for index, item in enumerate(result["advice"], start=1):
            print("{0}. [{1}] {2}".format(index, item["tag"], item["title"]))
            print("   {0}".format(item["detail"]))
            print("   依据：{0}\n".format("；".join(item["basis"])))
    return 0


def cmd_minimal(args) -> int:
    """生成最小系统页，跑 ERC 与网表对账。"""
    from .builder import build_minimal_system
    from .eda_cli import EdaCli

    name = args.name or "cubebridge-minimal-{0}".format(int(time.time()))
    cli = EdaCli(exe_path=args.eda, timeout_ms=args.timeout)
    try:
        result = build_minimal_system(cli, args.parts, args.friendly, name)
    finally:
        # 失败也必须收尾：2026-12-09 实测，超时后若不停服务，会话会停在
        # "createProject 跑到一半"的状态，后续每条 invoke 都排队超时。
        cli.cleanup()
        cli.stop()

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("工程 {0}".format(result["projectUuid"]))
        if result.get("projectFriendly") and result["projectFriendly"] != args.friendly:
            print("注意：显示名撞车，实际用了 {0}".format(result["projectFriendly"]))
        print("器件 {0} 个，步骤 {1} 步".format(len(result["peripherals"]) + 1, len(result["steps"])))
        counts = result["erc"].get("counts") or {}
        detail = "，".join("{0} {1}".format(k, v) for k, v in sorted(counts.items())) or "无"
        print("ERC 违规 {0} 条（{1}）".format(result["erc"]["count"], detail))
        for net, pins in sorted(result["nets"].items()):
            print("网络 {0:<9} {1} 脚  {2}".format(net, len(pins), " ".join(pins)))
        if result["mismatches"]:
            for item in result["mismatches"]:
                print("对不上：{0} 期望 {1} 脚，实测 {2} 脚"
                      .format(item["net"], item["expected"], item["actual"]))
        print("网表对账：{0}".format("通过" if result["ok"] else "失败"))

    return 0 if result["ok"] else 1


def cmd_generate(args) -> int:
    """按 .ioc 契约生成原理图：赛事主路径，读 CubeMX 配置并落进 .eprj3 工程。"""
    from .builder import build_from_ioc
    from .eda_cli import EdaCli

    contract, issues = parse_ioc(args.ioc)
    errors = [item for item in issues if item.level == "error"]
    if errors:
        _print_issues(errors)
        return 1

    # 按 .ioc 的 Mcu.Name 查 CubeMX 官方库，动态生成该芯片的 pinmap 与最小系统模板。
    # 库不可用时退回 F103 默认模板，保证离线环境仍能跑历史案例。
    from .builder import DEFAULT_TEMPLATE, minimal_template_from_chip
    from .chipdb import ChipDb
    from .ioc_parser import get_chip_db
    db = get_chip_db()
    chip_info = db.find(contract.mcu_name) if db is not None else None
    dynamic_pinmap = None
    if chip_info is not None:
        template = minimal_template_from_chip(chip_info)
        dynamic_pinmap = chip_info.to_pinmap()
    else:
        template = DEFAULT_TEMPLATE

    name = args.name or "cubebridge-{0}".format(int(time.time()))
    cli = EdaCli(exe_path=args.eda, timeout_ms=args.timeout)
    try:
        result = build_from_ioc(cli, contract, args.parts, args.friendly, name,
                                ioc_source=args.ioc, template=template,
                                pinmap=PinMap.load_from_dict(dynamic_pinmap)
                                if dynamic_pinmap is not None else None)
    finally:
        cli.cleanup()
        cli.stop()

    # 反向一致性检查：把 .ioc 契约与最终网表逐网络对账，形成闭环。
    # pinmap 优先用芯片库动态生成的；显式 --pinmap 参数覆盖之。
    from .verification import compare_contract_to_netlist
    pinmap_path = getattr(args, "pinmap", None)
    if pinmap_path and pinmap_path != str(DEFAULT_PINMAP):
        pinmap = PinMap.load(pinmap_path)
    elif dynamic_pinmap is not None:
        pinmap = PinMap.load_from_dict(dynamic_pinmap)
    else:
        pinmap = PinMap.load(str(DEFAULT_PINMAP))
    verification = compare_contract_to_netlist(
        contract, pinmap, result["nets"], result["expectedPinCount"])
    result["verification"] = verification

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("来源 .ioc：{0}".format(args.ioc))
        print("工程 UUID：{0}".format(result["projectUuid"]))
        print("额外信号：{0}".format(
            "、".join("{0}→{1}".format(p, n) for p, n in result["extraNets"]) or "无"))
        print("器件 {0} 个，步骤 {1} 步".format(
            len(result["peripherals"]) + 1, len(result["steps"])))
        print("网表对账：{0}（{1} 个网络）".format(
            "通过" if result["ok"] else "失败", len(result["nets"])))
        for item in result["mismatches"]:
            print("对不上：{0} 期望 {1} 脚，实测 {2} 脚"
                  .format(item["net"], item["expected"], item["actual"]))
        v = result["verification"]
        print("契约反向对账：{0}（检查 {1} 个信号）".format(
            "通过" if v["ok"] else "失败", v["checked"]))
    return 0 if (result["ok"] and result["verification"]["ok"]) else 1


def build_parser() -> argparse.ArgumentParser:
    """装配命令行参数。"""
    parser = argparse.ArgumentParser(prog="cubebridge", description="CubeMX .ioc → 立创EDA 协同工具")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, handler, help_text in (
        ("parse", cmd_parse, "解析 .ioc 并输出引脚契约表"),
        ("check", cmd_check, "解析后用映射表做三重断言"),
        ("advice", cmd_advice, "根据 .ioc 配置生成 CubeMX 优化提示"),
    ):
        item = sub.add_parser(name, help=help_text)
        item.add_argument("ioc", help=".ioc 文件路径")
        item.add_argument("--pinmap", default=str(DEFAULT_PINMAP), help="映射表 JSON 路径")
        item.add_argument("--json", action="store_true", help="以 JSON 输出")
        item.set_defaults(handler=handler)

    minimal = sub.add_parser("minimal", help="生成 F103C8T6 最小系统原理图并做网表对账")
    minimal.add_argument("--eda", default=None, help="lceda-pro.exe 路径，缺省自动探测")
    minimal.add_argument("--parts", default=str(DEFAULT_PARTS), help="器件注册表 JSON 路径")
    minimal.add_argument("--friendly", default="CubeBridge Minsys", help="工程友好名（纯 ASCII，中文名会让 createProject 卡死）")
    minimal.add_argument("--name", default=None, help="工程名（字母数字中划线），缺省按时间戳生成")
    minimal.add_argument("--timeout", type=int, default=300000, help="单条命令超时毫秒（赛事版 CLI 单条可达 50s+，180s 偏紧）")
    minimal.add_argument("--json", action="store_true", help="以 JSON 输出")
    minimal.set_defaults(handler=cmd_minimal)

    generate = sub.add_parser("generate", help="按 .ioc 生成原理图（赛事主路径）")
    generate.add_argument("ioc", help="STM32CubeMX 存出的 .ioc 路径")
    generate.add_argument("--eda", default=None, help="lceda-pro.exe 路径，缺省自动探测")
    generate.add_argument("--parts", default=str(DEFAULT_PARTS), help="器件注册表 JSON 路径")
    generate.add_argument("--pinmap", default=str(DEFAULT_PINMAP), help="引脚映射表 JSON 路径（反向对账用）")
    generate.add_argument("--friendly", default="CubeBridge Minsys", help="工程友好名（纯 ASCII，中文名会让 createProject 卡死）")
    generate.add_argument("--name", default=None, help="工程名，缺省按时间戳生成")
    generate.add_argument("--timeout", type=int, default=300000, help="单条命令超时毫秒（赛事版 CLI 单条可达 50s+，180s 偏紧）")
    generate.add_argument("--json", action="store_true", help="以 JSON 输出")
    generate.set_defaults(handler=cmd_generate)
    return parser


def main(argv=None) -> int:
    """命令行主函数，返回进程退出码。"""
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except CubebridgeError as exc:
        print("失败：{0}".format(exc), file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print("文件不存在：{0}".format(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
