"""CubeMX 官方芯片数据库解析层。

设计依据：STM32CubeMX 安装目录下 db/mcu/*.xml 是 ST 官方的全系列 MCU 数据库
（本机实测 2127 个文件，从 STM32C0 到 H7 全覆盖）。每个 XML 含：
    <Mcu Name=... Family=... Package=...>        芯片与封装
    <Pin Name="PA9" Position="30" Type="I/O">   物理脚号与类型
        <Signal Name="USART1_TX"/>              该脚支持的复用功能

关键发现：.ioc 里的 Mcu.Name 字段（如 STM32F103C(8-B)Tx）就是 XML 文件名，
不需要任何人工映射表——这是本层能自动覆盖全系列的根本原因。

对外接口：
    ChipDb.discover(cubemx_path) -> ChipDb
    ChipDb.find(mcu_name) -> ChipInfo
    ChipInfo.to_pinmap() -> dict        可直接交给 PinMap.load 的数据结构
    ChipInfo.minimal_pins() -> dict     最小系统需要的固定脚名（按信号反查）
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .errors import PinmapError

#: XML 根节点和子元素的命名空间（ST 的固定 URI）
XML_NS = "{http://mcd.rou.st.com/modules.php?name=mcu}"

#: 芯片名里的括号表示Flash/引脚兼容组，如 STM32F103C(8-B)Tx
#: 文件名本身就是这个字符串，直接当索引用
MCU_FILE_GLOB = "*.xml"

#: 电源脚的规范化：VDD/VDD_1/VDD_2 都算电源，VSS 同理
POWER_NAME_RE = re.compile(r"^(VDDA|VSSA|VDD(?:_\d+)?|VSS(?:_\d+)?|VBAT|VREF[+-]|VCAP_\d+)$", re.I)

#: 最小系统固定脚的识别信号（在 <Signal Name=...> 里找）
SIGNAL_OSC_IN = ("RCC_OSC_IN", "OSC_IN")
SIGNAL_OSC_OUT = ("RCC_OSC_OUT", "OSC_OUT")
#: 不同系列的 SWD 信号名差异很大：F1/F4 用 SYS_JTMS-SWDIO，
#: G0/L4 用 SYS_SWDIO，部分系列直接叫 SWDIO。按优先级逐个尝试。
SIGNAL_SWDIO = ("SYS_JTMS-SWDIO", "JTMS-SWDIO", "SYS_SWDIO", "SWDIO")
SIGNAL_SWCLK = ("SYS_JTCK-SWCLK", "JTCK-SWCLK", "SYS_SWCLK", "SWCLK")

#: 电源脚在 pinmap 里的 kind 归类
TYPE_TO_KIND = {
    "I/O": "io",
    "Power": "power",
    "Reset": "reset",
    "Boot": "boot",
}


@dataclass
class ChipPin:
    """一个物理脚位。"""
    name: str
    position: int
    kind: str
    signals: List[str] = field(default_factory=list)


@dataclass
class ChipInfo:
    """一颗芯片（准确说是 CubeMX 里的一个 RefName，对应一个封装组）。"""
    mcu_name: str            # XML 文件名去掉 .xml，与 .ioc 的 Mcu.Name 一致
    family: str
    line: str
    package: str
    core: str = ""
    frequency: str = ""
    source: str = ""
    pins: List[ChipPin] = field(default_factory=list)

    @property
    def max_pin(self) -> int:
        return max((p.position for p in self.pins), default=0)

    def to_pinmap(self) -> dict:
        """转成 pinmap.load 能直接吃的字典。

        symbol_pin 取 Position（物理脚号）。已实测 F103C8T6 的立创符号
        pinNumber 就是封装脚号（PA5=15），这个规律对标准符号通用。
        signals 取 XML 里的全部 Signal Name，比手工表更全，复用校验更准。
        """
        return {
            "chip": self.mcu_name,
            "package": self.package,
            "source": "CubeMX 官方数据库 " + (self.source or self.mcu_name),
            "symbol_pin_source": "cubemx_db_position",
            "pins": [
                {
                    "symbol_pin": p.position,
                    "name": normalize_pin_name(p.name),
                    "kind": p.kind,
                    "signals": sorted(set(p.signals)),
                }
                for p in self.pins
            ],
        }

    def minimum_system_pins(self) -> dict:
        """从官方信号名反查最小系统需要的固定脚名。

        返回 {role: pin_name}：
            osc_in / osc_out / swdio / swclk / nrst / boot0
            vdd / vss / vdda / vssa / vbat
        电源脚可能有多个（VDD_1/2/3），返回列表；IO 信号取第一个匹配的脚。
        找不到就返回空串/空列表，由调用方决定告警还是跳过——不猜。
        """
        def find_signal(names) -> str:
            for wanted in names:
                for pin in self.pins:
                    if wanted in pin.signals:
                        return normalize_pin_name(pin.name)
            return ""

        def find_kind(kind) -> str:
            for pin in self.pins:
                if pin.kind == kind:
                    return normalize_pin_name(pin.name)
            return ""

        def find_power(exact: str) -> List[str]:
            """精确匹配电源脚族，避免 VDDA 被 VDD 的 startswith 误吞。"""
            upper = exact.upper()
            found = []
            for pin in self.pins:
                name = normalize_pin_name(pin.name)
                if name == upper or name.startswith(upper + "_"):
                    found.append(name)
            return sorted(set(found))

        return {
            "osc_in": find_signal(SIGNAL_OSC_IN),
            "osc_out": find_signal(SIGNAL_OSC_OUT),
            "swdio": find_signal(SIGNAL_SWDIO),
            "swclk": find_signal(SIGNAL_SWCLK),
            "nrst": find_kind("reset"),
            "boot0": find_kind("boot"),
            "vdd": find_power("VDD"),
            "vss": find_power("VSS"),
            "vdda": find_power("VDDA"),
            "vssa": find_power("VSSA"),
            "vbat": find_power("VBAT"),
        }


def normalize_pin_name(raw: str) -> str:
    """把 XML 的 Pin Name 规范化成脚名。

    实测的三种格式：
      F103: PC13-TAMPER-RTC  -> PC13     （按 '-' 截断）
      F746: PH0/OSC_IN       -> PH0      （按 '/' 截断）
      L476: PA13(JTMS/SWDIO) -> PA13     （按 '(' 截断）
    三种分隔符都要处理，否则 F7/H7/L4 的固定脚永远匹配不上。
    """
    if not raw:
        return ""
    name = str(raw)
    for sep in ("-", "/", "("):
        name = name.split(sep, 1)[0]
    return name.strip().upper()


def _text(elem, tag: str, ns: str = XML_NS) -> str:
    child = elem.find(ns + tag)
    return (child.text or "").strip() if child is not None and child.text else ""


def parse_chip_xml(path: Path) -> ChipInfo:
    """解析一个 CubeMX 芯片 XML。失败时抛 PinmapError，附带文件路径。"""
    try:
        root = ET.parse(str(path)).getroot()
    except (ET.ParseError, OSError) as exc:
        raise PinmapError("解析芯片数据库 {0} 失败：{1}".format(path, exc))

    mcu_name = path.stem
    ns = XML_NS

    pins: List[ChipPin] = []
    for elem in root.findall(ns + "Pin"):
        raw_name = elem.get("Name", "")
        try:
            position = int(elem.get("Position", "-1"))
        except ValueError:
            continue
        name = normalize_pin_name(raw_name)
        if not name or position < 1:
            continue
        raw_type = elem.get("Type", "")
        kind = TYPE_TO_KIND.get(raw_type, "io")
        signals = [sig.get("Name", "") for sig in elem.findall(ns + "Signal")]
        signals = [s for s in signals if s]
        pins.append(ChipPin(name=name, position=position, kind=kind, signals=signals))

    if not pins:
        # BGA/WLCSP 封装的 Position 是球位（A1/B2），不是数字脚号，
        # 无法用 pinNumber 在立创符号上定位——这类封装明确不支持，跳过而不是假装兼容。
        raise PinmapError("芯片数据库 {0} 没有数字脚号引脚（可能是 BGA/WLCSP 球位封装，暂不支持）"
                          .format(path))

    # 同名电源脚（VDD/VSS 各有多个物理脚）必须编号，否则生成 pinmap
    # 字典时后者覆盖前者，导致只接上一组电源。按封装脚号顺序编号 VDD_1/2/3。
    # 只处理出现多次的名字，单次出现的（VDDA/NRST/PA9 等）保持原样。
    counts: Dict[str, int] = {}
    for pin in pins:
        counts[pin.name] = counts.get(pin.name, 0) + 1
    seen: Dict[str, int] = {}
    for pin in pins:
        if counts[pin.name] > 1:
            seen[pin.name] = seen.get(pin.name, 0) + 1
            pin.name = "{0}_{1}".format(pin.name, seen[pin.name])

    return ChipInfo(
        mcu_name=mcu_name,
        family=root.get("Family", ""),
        line=root.get("Line", ""),
        package=root.get("Package", ""),
        core=_text(root, "Core", ns),
        frequency=_text(root, "Frequency", ns),
        source=str(path),
        pins=pins,
    )


class ChipDb:
    """CubeMX 芯片库索引。加载一次，多次查询。"""

    def __init__(self, mcu_dir: Path, index: Dict[str, Path], skipped_count: int = 0):
        self.mcu_dir = mcu_dir
        self._index = index
        self.skipped_count = skipped_count   # 球位封装等不支持的芯片数
        self._cache: Dict[str, ChipInfo] = {}

    @classmethod
    def discover(cls, cubemx_path=None) -> "ChipDb":
        """自动发现 CubeMX 安装目录下的 db/mcu。

        查找顺序：显式传入 → 环境变量 STM32CUBEMX_PATH → 常见安装位置。
        找不到时抛 PinmapError，提示用户设置环境变量。
        """
        candidates = []
        if cubemx_path:
            candidates.append(Path(cubemx_path))
        import os
        env_path = os.environ.get("STM32CUBEMX_PATH", "")
        if env_path:
            candidates.append(Path(env_path))
        candidates += [
            Path("F:/STM32CubeMX"),
            Path("C:/Program Files/STMicroelectronics/STM32Cube/STM32CubeMX"),
            Path("D:/STM32CubeMX"),
        ]

        mcu_dir = None
        for root in candidates:
            candidate = root / "db" / "mcu"
            if candidate.is_dir():
                mcu_dir = candidate
                break
        if mcu_dir is None:
            raise PinmapError(
                "找不到 STM32CubeMX 的 db/mcu 目录。请设置环境变量 "
                "STM32CUBEMX_PATH 指向 CubeMX 安装根目录，或调用 ChipDb.discover(path)")

        # 只索引有数字脚号的芯片（排除 BGA/WLCSP 球位封装）。
        # 解析失败的文件直接跳过，保证全系列里支持的那部分可用。
        index: Dict[str, Path] = {}
        skipped = 0
        for p in mcu_dir.glob(MCU_FILE_GLOB):
            if p.stem in ("compatibility", "families", "rules", "defines"):
                continue
            try:
                parse_chip_xml(p)
                index[p.stem] = p
            except PinmapError:
                skipped += 1
        if not index:
            raise PinmapError("芯片库里没有可用的数字脚号芯片：{0}".format(mcu_dir))
        return cls(mcu_dir=mcu_dir, index=index, skipped_count=skipped)

    def __len__(self) -> int:
        return len(self._index)

    @property
    def names(self):
        return sorted(self._index)

    def find(self, mcu_name: str) -> Optional[ChipInfo]:
        """按 .ioc 的 Mcu.Name 精确查芯片；找不到返回 None。"""
        if not mcu_name:
            return None
        key = str(mcu_name).strip()
        if key in self._cache:
            return self._cache[key]
        path = self._index.get(key)
        if path is None:
            return None
        info = parse_chip_xml(path)
        self._cache[key] = info
        return info

    def find_by_cpn(self, cpn: str) -> Optional[ChipInfo]:
        """按 CPN 模糊查（如 STM32F103C8T6 → STM32F103C(8-B)Tx）。

        CPN 不在 XML 文件名里，但同一封装组的文件名包含芯片型号的前缀。
        这里用"CPN 去尾部数字 + 括号通配"的方式匹配，仅用于用户手输 CPN 的场景；
        正常路径优先用 .ioc 里的 Mcu.Name 精确匹配。
        """
        if not cpn:
            return None
        # STM32F103C8T6 -> 找 STM32F103C 开头的文件
        m = re.match(r"^(STM32[A-Z0-9]+?[A-Z])(\d)", cpn)
        if not m:
            return None
        prefix = m.group(1)
        hits = [name for name in self._index if name.startswith(prefix)]
        if len(hits) == 1:
            return self.find(hits[0])
        # 多个候选时按 package 无法区分，返回 None 让调用方改用 Mcu.Name
        return None

    def pinmap_for(self, mcu_name: str):
        """直接产出 PinMap 对象（延迟导入，避免循环依赖）。"""
        from .pinmap import PinMap
        info = self.find(mcu_name)
        if info is None:
            raise PinmapError("芯片库里没有 {0}".format(mcu_name))
        import json
        return PinMap.load_from_dict(info.to_pinmap())
