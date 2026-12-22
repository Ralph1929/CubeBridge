"""`.ioc` 解析层。

只做三件事：把 INI 风格的键值对读出来、把脚位配置归拢成契约表、
对版本与结构做硬性检查。不做任何电路推断，也不读未在方案里定义的字段。

对外接口：
    parse_ioc(path) -> (Contract, List[Issue])
    load_contract(path) -> Contract      # 有 error 级问题就抛异常
"""

import re
from pathlib import Path
from typing import Dict, List, Tuple

from .contract import Contract, Issue, PinEntry
from .errors import IocFormatError

#: 支持的 .ioc 结构版本（CubeMX 6.x 写 File.Version=6）
SUPPORTED_FILE_VERSIONS = ("6",)

#: 已实测验证过的 CubeMX 版本；不在名单里只告警，不硬拒
VERIFIED_CUBEMX_VERSIONS = ("6.17.0",)

#: 芯片支持范围：从 CubeMX 官方数据库动态判定，不再写死单颗芯片。
#: 库不可用时降级为"仅告警"，避免断网/换机器时所有 .ioc 都解析失败。
from .chipdb import ChipDb  # noqa: E402  （放在常量后，避免与下方正则定义交错）

_CHIP_DB = None
_CHIP_DB_TRIED = False


def get_chip_db():
    """懒加载芯片库；失败返回 None，只告警不硬拒。"""
    global _CHIP_DB, _CHIP_DB_TRIED
    if not _CHIP_DB_TRIED:
        _CHIP_DB_TRIED = True
        try:
            _CHIP_DB = ChipDb.discover()
        except Exception:
            _CHIP_DB = None
    return _CHIP_DB

PIN_KEY_RE = re.compile(r"^(P[A-D]\d{1,2})\.(Signal|Mode|GPIO_Label|Locked|GPIOParameters)$")
PIN_NAME_RE = re.compile(r"^P[A-D]\d{1,2}$")
ESCAPE_RE = re.compile(r"\\(.)")
IP_INDEX_RE = re.compile(r"^Mcu\.IP(\d+)$")
PIN_INDEX_RE = re.compile(r"^Mcu\.Pin(\d+)$")

#: 读文件时依次尝试的编码，容错历史遗留的 GBK / 带 BOM 文件
DECODE_CHAIN = ("utf-8-sig", "utf-8", "gbk", "latin-1")


def _decode(path: Path) -> str:
    """按容错链解码源文件，`.ioc` 正常是 ASCII 或 UTF-8。"""
    raw = path.read_bytes()
    for encoding in DECODE_CHAIN:
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise IocFormatError("无法解码 {0}：试过 {1}".format(path, ", ".join(DECODE_CHAIN)))


def _unescape(value: str) -> str:
    """CubeMX 会把冒号写成 `\\:`，读进来还原成单字符。"""
    return ESCAPE_RE.sub(r"\1", value)


def _read_pairs(text: str) -> Dict[str, str]:
    """把键值对读成字典，跳过注释与空行，保留首次出现的值。"""
    pairs: Dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key not in pairs:
            pairs[key] = _unescape(value.strip())
    return pairs


def _collect_indexed(pairs: Dict[str, str], pattern: re.Pattern) -> List[str]:
    """收集 Mcu.IP0 / Mcu.Pin3 这类带序号的列表值，按序号排序返回。"""
    indexed = [(int(m.group(1)), pairs[key]) for key in pairs
               for m in [pattern.match(key)] if m]
    indexed.sort(key=lambda item: item[0])
    return [value for _, value in indexed]


def _check_count(pairs: Dict[str, str], count_key: str,
                 indexed: List[str], label: str) -> List[Issue]:
    """校验 xxxNb 声明的条数与实际条目数一致，抓文件被截断的情况。"""
    issues: List[Issue] = []
    declared = pairs.get(count_key, "")
    if declared == "":
        issues.append(Issue("error", "COUNT_MISSING",
                            "缺少 {0}，无法确认 {1} 是否完整".format(count_key, label)))
        return issues
    if not declared.isdigit():
        issues.append(Issue("error", "COUNT_NOT_INT",
                            "{0} 不是整数：{1}".format(count_key, declared)))
        return issues
    if int(declared) != len(indexed):
        issues.append(Issue("error", "COUNT_MISMATCH",
                            "{0} 声明 {1} 条，实际读到 {2} 条，文件可能被截断"
                            .format(count_key, declared, len(indexed))))
    return issues


def _base_pin_name(entry: str) -> str:
    """把 `PC13-TAMPER-RTC` 这类条目还原成脚名 PC13；虚拟条目返回空串。"""
    head = entry.split("-")[0].strip()
    return head if PIN_NAME_RE.match(head) else ""


def parse_ioc(path) -> Tuple[Contract, List[Issue]]:
    """解析一份 `.ioc`，返回契约表与诊断列表（error 级问题不抛异常）。"""
    source = Path(path)
    if not source.is_file():
        raise IocFormatError("找不到 .ioc 文件：{0}".format(source))

    pairs = _read_pairs(_decode(source))
    issues: List[Issue] = []

    contract = Contract(
        source_path=str(source),
        mcu_cpn=pairs.get("Mcu.CPN", ""),
        mcu_name=pairs.get("Mcu.Name", pairs.get("Mcu.UserName", "")),
        package=pairs.get("Mcu.Package", ""),
        cubemx_version=pairs.get("MxCube.Version", ""),
        file_version=pairs.get("File.Version", ""),
    )

    issues.extend(_check_version(contract))
    issues.extend(_check_target(contract))

    ip_entries = _collect_indexed(pairs, IP_INDEX_RE)
    pin_entries = _collect_indexed(pairs, PIN_INDEX_RE)
    issues.extend(_check_count(pairs, "Mcu.IPNb", ip_entries, "外设列表"))
    issues.extend(_check_count(pairs, "Mcu.PinNb", pin_entries, "引脚列表"))
    contract.ips = ip_entries

    declared_pins: List[str] = []
    for entry in pin_entries:
        base = _base_pin_name(entry)
        if base:
            declared_pins.append(base)
            contract.pins.setdefault(base, PinEntry(name=base))

    issues.extend(_merge_pin_settings(pairs, contract, declared_pins))
    return contract, issues


def _check_version(contract: Contract) -> List[Issue]:
    """结构版本必须支持，CubeMX 版本只做白名单告警。"""
    issues: List[Issue] = []
    if contract.file_version not in SUPPORTED_FILE_VERSIONS:
        issues.append(Issue("error", "FILE_VERSION",
                            "File.Version={0} 不在支持范围 {1}，拒绝解析"
                            .format(contract.file_version or "(缺失)",
                                    "/".join(SUPPORTED_FILE_VERSIONS))))
        return issues
    if not contract.cubemx_version:
        issues.append(Issue("warning", "CUBEMX_VERSION_MISSING",
                            "缺少 MxCube.Version，无法判断 .ioc 出自哪个版本"))
    elif contract.cubemx_version not in VERIFIED_CUBEMX_VERSIONS:
        issues.append(Issue("warning", "CUBEMX_VERSION_UNVERIFIED",
                            "MxCube.Version={0} 未在已验证名单 {1} 内，字段可能有漂移"
                            .format(contract.cubemx_version,
                                    "/".join(VERIFIED_CUBEMX_VERSIONS))))
    return issues


def _check_target(contract: Contract) -> List[Issue]:
    """按 CubeMX 官方芯片库判定支持范围：命中即支持，未命中告警。

    判据优先用 Mcu.Name（.ioc 里就是芯片库 XML 文件名，精确匹配），
    CPN 只做兜底提示。库本身不可用时不阻断解析。
    """
    issues: List[Issue] = []
    db = get_chip_db()
    if db is None:
        issues.append(Issue("warning", "CHIP_DB_UNAVAILABLE",
                            "找不到 CubeMX 芯片库，跳过芯片支持性检查；"
                            "请设置 STM32CUBEMX_PATH 指向 CubeMX 安装目录"))
        return issues

    mcu_name = (contract.mcu_name or "").strip()
    if mcu_name and db.find(mcu_name) is not None:
        return issues  # 精确命中，芯片与封装都天然匹配（XML 自带 Package）

    # 没有 Mcu.Name 时按 CPN 模糊找
    if not mcu_name and db.find_by_cpn(contract.mcu_cpn) is not None:
        return issues

    issues.append(Issue("error", "MCU_UNSUPPORTED",
                        "芯片库里找不到 {0}（CPN={1} / Package={2}）；"
                        "当前库含 {3} 颗 STM32，请确认 CubeMX 版本与 .ioc 来源"
                        .format(mcu_name or "(缺 Mcu.Name)", contract.mcu_cpn or "(缺失)",
                                contract.package or "(缺失)", len(db))))
    return issues


def _merge_pin_settings(pairs: Dict[str, str], contract: Contract,
                        declared_pins: List[str]) -> List[Issue]:
    """把 PA5.Signal / PA5.Mode 这类散字段并进契约表，并检查两边是否对得上。"""
    issues: List[Issue] = []
    seen = set(declared_pins)

    for key, value in pairs.items():
        matched = PIN_KEY_RE.match(key)
        if not matched:
            continue
        pin_name, field_name = matched.groups()
        if pin_name not in seen:
            issues.append(Issue("warning", "PIN_NOT_DECLARED",
                                "{0} 有配置但没出现在 Mcu.PinN 列表里，已补进契约表"
                                .format(pin_name), pin=pin_name))
            contract.pins.setdefault(pin_name, PinEntry(name=pin_name))

        pin = contract.pins[pin_name]
        if field_name == "Signal":
            pin.signal = value
        elif field_name == "Mode":
            pin.mode = value
        elif field_name == "GPIO_Label":
            pin.label = value
        elif field_name == "GPIOParameters":
            pin.gpio_params = value
        elif field_name == "Locked":
            pin.locked = value.lower() == "true"

    for pin_name, pin in contract.pins.items():
        if not pin.signal:
            issues.append(Issue("warning", "PIN_WITHOUT_SIGNAL",
                                "{0} 已声明但没有任何 Signal，按未使用处理"
                                .format(pin_name), pin=pin_name))
    return issues


def load_contract(path) -> Contract:
    """解析并在存在 error 级问题时抛异常，供命令行与测试直接调用。"""
    contract, issues = parse_ioc(path)
    errors = [item for item in issues if item.level == "error"]
    if errors:
        detail = "；".join("{0}({1})".format(item.code, item.message) for item in errors)
        raise IocFormatError("解析 {0} 失败：{1}".format(path, detail))
    return contract
