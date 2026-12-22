"""引脚映射层：CubeMX 脚名 ↔ 立创符号脚号。

这是全项目最容易出错的一层，所以单独成模块、数据外置、加载即断言。
数据文件里 symbol_pin 是"封装脚号"，初值为 assumed，等符号库核实后改成 verified。

对外接口：
    PinMap.load(path) -> PinMap
    PinMap.check(contract) -> List[Issue]       # 三重断言
    PinMap.resolve(contract) -> List[PinBinding]
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from .contract import Contract, Issue
from .errors import PinmapError

#: 本项目需要覆盖的外设信号前缀；其它外设（TIM/ADC/CAN/USB）不在第一版范围
COVERED_SIGNAL_PREFIXES = ("USART", "SPI", "I2C", "GPIO", "SYS", "RCC")

#: GPIO 类信号对任意 io 脚都合法，不需要逐个脚列
GENERIC_GPIO_SIGNALS = ("GPIO_Input", "GPIO_Output", "GPIO_Analog")

VALID_SYMBOL_PIN_RANGE = (1, 48)
VALID_KINDS = ("power", "io", "reset", "boot")

#: 立创符号的 pinName 会带功能后缀，如 PC13-TAMPER-RTC、PC14-OSC32_IN，按此分隔符截断
PIN_NAME_SUFFIX_SEPARATOR = "-"


def normalize_symbol_pin_name(raw_name: str) -> str:
    """把立创符号里的引脚名规范化成数据手册脚名。

    2026-12-09 实测：STM32F103C8T6 符号里 PC13 的 pinName 是 "PC13-TAMPER-RTC"，
    PC14 是 "PC14-OSC32_IN"。不截断就永远匹配不上映射表里的 "PC13"。
    """
    if not raw_name:
        return ""
    head = str(raw_name)
    # F1: PC13-TAMPER-RTC / F7: PH0/OSC_IN / L4: PA13(JTMS/SWDIO)
    for sep in (PIN_NAME_SUFFIX_SEPARATOR, "/", "("):
        head = head.split(sep, 1)[0]
    return head.strip().upper()



@dataclass
class PinDef:
    """映射表里的一条脚位定义。"""

    symbol_pin: int
    name: str
    kind: str
    signals: List[str]


@dataclass
class PinBinding:
    """契约里一个脚位落到符号上的结果。"""

    name: str
    symbol_pin: int
    signal: str

    def to_dict(self) -> dict:
        return {"name": self.name, "symbol_pin": self.symbol_pin, "signal": self.signal}


class PinMap:
    """LQFP48 映射表。构造后即为只读，所有检查都不改动内部状态。"""

    def __init__(self, chip: str, package: str, source: str,
                 symbol_pin_source: str, pins: Dict[str, PinDef]):
        self.chip = chip
        self.package = package
        self.source = source
        self.symbol_pin_source = symbol_pin_source
        self.pins = pins
        self._by_symbol_pin = {pin.symbol_pin: pin for pin in pins.values()}

    @classmethod
    def load(cls, path) -> "PinMap":
        """读映射表并对数据自身做完整性检查，数据坏了直接抛异常。"""
        source_path = Path(path)
        if not source_path.is_file():
            raise PinmapError("找不到映射表：{0}".format(source_path))
        data = json.loads(source_path.read_text(encoding="utf-8"))
        return cls.load_from_dict(data)

    @classmethod
    def load_from_dict(cls, data: dict) -> "PinMap":
        """从字典构造映射表（供芯片库动态生成使用，不落盘）。"""
        pins: Dict[str, PinDef] = {}
        for item in data.get("pins", []):
            name = item.get("name", "")
            if not name:
                raise PinmapError("映射表里存在没有 name 的条目：{0}".format(item))
            if name in pins:
                raise PinmapError("映射表里脚名重复：{0}".format(name))
            pins[name] = PinDef(
                symbol_pin=int(item.get("symbol_pin", -1)),
                name=name,
                kind=item.get("kind", ""),
                signals=list(item.get("signals", [])),
            )

        pinmap = cls(
            chip=data.get("chip", ""),
            package=data.get("package", ""),
            source=data.get("source", ""),
            symbol_pin_source=data.get("symbol_pin_source", ""),
            pins=pins,
        )
        pinmap._assert_self_consistent()
        return pinmap

    def _assert_self_consistent(self) -> None:
        """第一重自检：脚号在范围内、不重复、kind 合法。数据错就不能往下走。

        范围按本芯片实际最大脚号推断（LQFP48 到 LQFP100/144 都支持），
        不再写死 (1,48)——写死会让 F4/F7/H7 的大封装全部误判为非法。
        """
        high = max((pin.symbol_pin for pin in self.pins.values()), default=0)
        low = 1
        if high < low:
            raise PinmapError("映射表 {0} 没有任何有效脚号".format(self.chip))
        used: Dict[int, str] = {}
        for name, pin in self.pins.items():
            if pin.kind not in VALID_KINDS:
                raise PinmapError("{0} 的 kind={1} 不合法，应为 {2}"
                                  .format(name, pin.kind, "/".join(VALID_KINDS)))
            if not low <= pin.symbol_pin <= high:
                raise PinmapError("{0} 的 symbol_pin={1} 超出 {2}–{3}"
                                  .format(name, pin.symbol_pin, low, high))
            if pin.symbol_pin in used:
                raise PinmapError("脚号 {0} 被 {1} 和 {2} 同时占用"
                                  .format(pin.symbol_pin, used[pin.symbol_pin], name))
            used[pin.symbol_pin] = name

    def symbol_pin_of(self, name: str) -> int:
        """按脚名查符号脚号，查不到抛异常——不返回 None 让调用方糊过去。"""
        pin = self.pins.get(name)
        if pin is None:
            raise PinmapError("映射表里没有 {0}".format(name))
        return pin.symbol_pin

    def lookup_symbol_pin(self, raw_name: str) -> PinDef:
        """按立创符号里的原始引脚名查定义，自动截掉功能后缀。"""
        name = normalize_symbol_pin_name(raw_name)
        pin = self.pins.get(name)
        if pin is None:
            raise PinmapError("符号脚 {0}（规范化后 {1}）在映射表里查不到"
                              .format(raw_name, name))
        return pin

    def verify_against_symbol(self, symbol_pins) -> List[Issue]:
        """拿真实符号的引脚清单反向核对映射表。

        symbol_pins 形如 [{"pinNumber": "15", "pinName": "PA5"}, ...]，
        取自 EDA 的 getAllPinsByPrimitiveId。三类问题都要报：
        脚号与映射表不一致、映射表有而符号没有、符号有而映射表没有。
        """
        issues: List[Issue] = []
        seen: Dict[str, str] = {}

        for raw in symbol_pins:
            raw_name = str(raw.get("pinName", ""))
            name = normalize_symbol_pin_name(raw_name)
            if not name:
                continue
            if name in seen:
                issues.append(Issue("error", "SYMBOL_PIN_DUPLICATED",
                                    "符号里有两个引脚都叫 {0}".format(name), pin=name))
                continue
            seen[name] = name

            pin_def = self.pins.get(name)
            if pin_def is None:
                issues.append(Issue("warning", "SYMBOL_PIN_UNMAPPED",
                                    "符号脚 {0}（原样 {1}）在映射表里没有条目"
                                    .format(name, raw_name), pin=name))
                continue

            try:
                actual = int(str(raw.get("pinNumber", "")).strip())
            except ValueError:
                issues.append(Issue("error", "SYMBOL_PIN_NUMBER_INVALID",
                                    "符号脚 {0} 的 pinNumber 不是整数：{1}"
                                    .format(name, raw.get("pinNumber")), pin=name))
                continue

            if actual != pin_def.symbol_pin:
                issues.append(Issue("error", "SYMBOL_PIN_MISMATCH",
                                    "符号脚 {0} 实际是 {1} 号，映射表写的是 {2} 号"
                                    .format(name, actual, pin_def.symbol_pin), pin=name))

        for name in sorted(self.pins):
            if name not in seen:
                issues.append(Issue("warning", "PINMAP_ENTRY_ABSENT_IN_SYMBOL",
                                    "映射表有 {0}，符号里找不到同名脚".format(name), pin=name))
        return issues


    def check(self, contract: Contract) -> List[Issue]:
        """对契约做三重断言，返回全部问题而不是遇到第一个就返回。"""
        issues: List[Issue] = []

        if contract.mcu_cpn and contract.mcu_cpn != self.chip:
            issues.append(Issue("error", "CHIP_MISMATCH",
                                "契约芯片 {0} 与映射表 {1} 不一致"
                                .format(contract.mcu_cpn, self.chip)))

        for name, entry in sorted(contract.pins.items()):
            pin_def = self.pins.get(name)
            if pin_def is None:
                issues.append(Issue("error", "PIN_UNKNOWN",
                                    "{0} 在 LQFP48 映射表里不存在".format(name), pin=name))
                continue
            if not entry.signal:
                continue
            issues.extend(self._check_signal(name, entry.signal, pin_def))
        return issues

    def _check_signal(self, name: str, signal: str, pin_def: PinDef) -> List[Issue]:
        """校验信号与脚位的复用关系是否成立。"""
        if pin_def.kind != "io":
            return [Issue("error", "SIGNAL_ON_FIXED_PIN",
                          "{0} 是 {1} 脚，不能配 {2}"
                          .format(name, pin_def.kind, signal), pin=name)]

        if signal in GENERIC_GPIO_SIGNALS:
            return []

        covered = any(signal.startswith(prefix) for prefix in COVERED_SIGNAL_PREFIXES)
        if not covered:
            return [Issue("warning", "SIGNAL_NOT_COVERED",
                          "{0} 的 {1} 属于第一版未覆盖的外设，跳回复用校验"
                          .format(name, signal), pin=name)]

        if signal not in pin_def.signals:
            return [Issue("error", "SIGNAL_NOT_ON_PIN",
                          "{0} 不支持 {1}，可选：{2}"
                          .format(name, signal, "/".join(pin_def.signals) or "无"),
                          pin=name)]
        return []

    def resolve(self, contract: Contract) -> List[PinBinding]:
        """把契约落成"脚名 → 符号脚号 → 信号"的绑定清单，按符号脚号排序。"""
        bindings = [
            PinBinding(name=name, symbol_pin=self.symbol_pin_of(name), signal=entry.signal)
            for name, entry in contract.configured_pins().items()
        ]
        bindings.sort(key=lambda item: item.symbol_pin)
        return bindings
