"""CubeBridge：CubeMX `.ioc` → 引脚契约表 → 立创EDA 原理图。

第一版只做 STM32F103C8T6 / LQFP48，只做原理图生成与三验闭环。
"""

__version__ = "0.1.0"

from .contract import Contract, Issue, PinEntry
from .errors import CubebridgeError, IocFormatError, PinmapError
from .ioc_parser import load_contract, parse_ioc
from .pinmap import PinBinding, PinMap

__all__ = [
    "Contract", "Issue", "PinEntry",
    "CubebridgeError", "IocFormatError", "PinmapError",
    "parse_ioc", "load_contract",
    "PinMap", "PinBinding",
]
