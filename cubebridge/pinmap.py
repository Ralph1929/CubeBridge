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
        """第一重自检：脚号在范围内、不重复、kind 合法。数据错就不能往下走。"""
        low, high = VALID_SYMBOL_PIN_RANGE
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
