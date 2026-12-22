"""反向一致性检查：把 .ioc 契约与原理图网表逐脚对账。

赛事立项时承诺的是"双向协同"——不只是 CubeMX → EDA 单向生成，
还要能验证"生成的原理图确实反映了 CubeMX 的配置"。本模块就是这一步。

设计取舍：
    契约源用 .ioc，不用 main.h。原因是赛规/README 里明确"CubeMX 只需 Ctrl+S，
    不用 Generate Code"，用户未必生成 main.h；而 .ioc 随时都有，且是同一份事实源。
    若用户另外生成了 main.h，可用 parse_main_h() 做第二重交叉校验（可选）。
"""

import re
from typing import Dict, List, Optional, Tuple

from .contract import Contract
from .pinmap import PinMap


#: CubeMX 信号名 → 原理图模板网络名。这些信号由最小系统模板接好，
#: 但 CubeMX 用的是带子系统前缀的全名，对账时要归一到模板网络名。
SIGNAL_NET_ALIASES = {
    "SYS_JTMS-SWDIO": "SWDIO",
    "SYS_JTCK-SWCLK": "SWCLK",
    "JTMS-SWDIO": "SWDIO",
    "JTCK-SWCLK": "SWCLK",
    "RCC_OSC_IN": "OSC_IN",
    "RCC_OSC_OUT": "OSC_OUT",
    "RCC_OSC32_IN": "OSC32_IN",
    "RCC_OSC32_OUT": "OSC32_OUT",
}


def signal_to_net(signal: str, label: str = "") -> str:
    """把 .ioc 的信号/Label 归一成原理图上的网络名。

    User Label 优先（用户起的名字就是网络名）；否则按别名表归一带前缀的
    CubeMX 系统信号名；其余原样返回。
    """
    name = (label or "").strip()
    if name:
        return name
    return SIGNAL_NET_ALIASES.get((signal or "").strip(), (signal or "").strip())


def expected_signal_bindings(contract: Contract, pinmap: PinMap) -> Dict[str, str]:
    """从 .ioc 契约算出"每个信号脚应该挂到哪个网络"。

    返回 {网络名: 网络名}（值恒等于键，便于与网表的 dict 直接比对）。
    命名规则与 builder 保持一致：Label 优先，系统信号走别名表归一。
    """
    bindings = {}
    for entry in contract.configured_pins().values():
        signal = (entry.signal or "").strip()
        # 通用 GPIO 模式（GPIO_Output/GPIO_Input/GPIO_Analog）没有具体网络名，
        # 生成器也不会为未命名的普通 GPIO 引出端口，对账时必须跳过，
        # 否则换芯片后残留的 GPIO 配置会被误报为缺失网络。
        if signal.startswith("GPIO_") and not (entry.label or "").strip():
            continue
        net = signal_to_net(entry.signal, entry.label)
        if net:
            bindings[net] = net
    return bindings


def parse_main_h(text: str) -> Dict[str, str]:
    """解析 CubeMX 生成的 main.h，提取 GPIO 引脚宏。

    main.h 的典型形式：
        #define LED_RUN_Pin GPIO_PIN_5
        #define LED_RUN_GPIO_Port GPIOA
    返回 {宏前缀: "GPIOA.5"}，例如 {"LED_RUN": "GPIOA.5"}。
    只关心 *_Pin / *_GPIO_Port 成对出现的宏；其余（如波特率）忽略。
    """
    pins: Dict[str, str] = {}
    ports: Dict[str, str] = {}
    pin_re = re.compile(r"^\s*#define\s+(\w+)_Pin\s+GPIO_PIN_(\d+)\s*$", re.M)
    port_re = re.compile(r"^\s*#define\s+(\w+)_GPIO_Port\s+(GPIO[A-Z])\s*$", re.M)
    for match in pin_re.finditer(text):
        pins[match.group(1)] = match.group(2)
    for match in port_re.finditer(text):
        ports[match.group(1)] = match.group(2)
    result = {}
    for name in pins:
        if name in ports:
            result[name] = "{0}.{1}".format(ports[name], pins[name])
    return result


def compare_contract_to_netlist(contract: Contract, pinmap: PinMap,
                                 nets: Dict[str, List[str]],
                                 expected_pin_counts: Dict[str, int]) -> dict:
    """把契约与网表逐网络对账，输出差异清单。

    nets 来自 build_from_ioc 结果的 ["nets"]，即 {网络名: [引脚列表]}。
    expected_pin_counts 来自 ["expectedPinCount"]，是最小系统模板的期望脚数。
    返回 dict：ok / checked / mismatches / missing / notes。
    """
    expected = expected_signal_bindings(contract, pinmap)
    mismatches: List[dict] = []
    missing: List[str] = []

    for net in sorted(expected):
        pins = nets.get(net)
        if pins is None:
            missing.append(net)
            continue
        if len(pins) < 1:
            mismatches.append({"net": net, "reason": "网络存在但没有引脚"})

    # 模板网络（3V3/GND/SWDIO 等）的脚数对账
    for net, count in sorted(expected_pin_counts.items()):
        got = len(nets.get(net, []))
        if got != count:
            mismatches.append({"net": net, "reason": "模板脚数不符",
                               "expected": count, "actual": got})

    return {
        "ok": not mismatches and not missing,
        "checked": len(expected),
        "mismatches": mismatches,
        "missing": missing,
        "notes": ["契约源：.ioc（无需 Generate Code）"],
    }


GPIO_LOCATION_RE = re.compile(r"^GPIO([A-Z])\.(\d+)$")


def parse_gpio_location(location: str) -> Optional[str]:
    """把 main.h 里的 "GPIOA.5" 转成符号脚名 "PA5"。无法解析时返回 None。"""
    match = GPIO_LOCATION_RE.match((location or "").strip())
    if not match:
        return None
    return "P{0}{1}".format(match.group(1), match.group(2))


def compare_main_h_to_contract(contract: Contract, main_h_bindings: Dict[str, str],
                                pinmap: PinMap) -> dict:
    """第二重交叉校验：main.h 的引脚宏 vs .ioc 契约。

    把 main.h 的 "GPIOA.5" 反查成符号脚名 "PA5"，再看 .ioc 是否把它配成了
    同名信号（User Label）。返回 ok / matched / mismatches。
    """
    matched = []
    mismatches = []
    for macro, location in sorted(main_h_bindings.items()):
        pin_name = parse_gpio_location(location)
        if pin_name is None:
            mismatches.append({"macro": macro, "location": location,
                               "reason": "无法解析 GPIO 位置"})
            continue
        entry = contract.pins.get(pin_name)
        if entry is None:
            mismatches.append({"macro": macro, "pin": pin_name, "location": location,
                               "reason": ".ioc 中找不到该脚"})
            continue
        # CubeMX 的宏名一般是信号名（USART1_TX）或 User Label（LED_RUN）。
        # 两者任一匹配即算一致；系统信号带前缀时用别名表归一后再比。
        candidates = {
            (entry.label or "").strip(),
            (entry.signal or "").strip(),
            signal_to_net(entry.signal, entry.label),
        }
        candidates.discard("")
        if macro in candidates:
            matched.append({"macro": macro, "pin": pin_name, "location": location,
                            "signal": entry.signal})
        else:
            mismatches.append({"macro": macro, "pin": pin_name, "location": location,
                               "expectedOneOf": sorted(candidates),
                               "reason": "宏名与 .ioc 中该脚的信号/Label 都不符"})
    return {
        "ok": not mismatches,
        "matched": matched,
        "mismatches": mismatches,
    }
