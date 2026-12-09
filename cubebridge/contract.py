"""引脚契约表：`.ioc` 解析后的唯一中间产物。

契约表只承载"确定的事实"——芯片、封装、每个脚位被配成什么信号，
不做任何电路推断。下游的模板生成、网表比对都以本结构为准。
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

#: 端口脚名的合法形态，例如 PA5、PC13、PD0
PORT_PIN_PREFIXES = ("PA", "PB", "PC", "PD")


@dataclass
class Issue:
    """一条诊断信息。level 取 error 时调用方必须中止。"""

    level: str
    code: str
    message: str
    pin: Optional[str] = None

    def to_dict(self) -> dict:
        data = {"level": self.level, "code": self.code, "message": self.message}
        if self.pin is not None:
            data["pin"] = self.pin
        return data


@dataclass
class PinEntry:
    """一个脚位在 `.ioc` 里的配置。"""

    name: str
    signal: str = ""
    mode: str = ""
    label: str = ""
    locked: bool = False
    gpio_params: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "signal": self.signal,
            "mode": self.mode,
            "label": self.label,
            "locked": self.locked,
            "gpio_params": self.gpio_params,
        }


@dataclass
class Contract:
    """一份 `.ioc` 的完整契约。"""

    source_path: str = ""
    mcu_cpn: str = ""
    mcu_name: str = ""
    package: str = ""
    cubemx_version: str = ""
    file_version: str = ""
    ips: List[str] = field(default_factory=list)
    pins: Dict[str, PinEntry] = field(default_factory=dict)

    def configured_pins(self) -> Dict[str, PinEntry]:
        """只返回真的被分配了信号的脚位。"""
        return {name: pin for name, pin in self.pins.items() if pin.signal}

    def to_dict(self) -> dict:
        return {
            "source_path": self.source_path,
            "mcu_cpn": self.mcu_cpn,
            "mcu_name": self.mcu_name,
            "package": self.package,
            "cubemx_version": self.cubemx_version,
            "file_version": self.file_version,
            "ips": list(self.ips),
            "pins": {name: pin.to_dict() for name, pin in sorted(self.pins.items())},
        }
