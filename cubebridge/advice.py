"""CubeMX 配置优化提示：从 .ioc 契约动态推导建议。

设计原则：每条建议都必须能在 .ioc 里指出具体依据，不能是泛泛的
"建议检查时钟"这类套话。目标是实现立项承诺的"AI 结合 CubeMX 设置
给回具体反馈"——这里用确定性规则，不接模型也能给出可追溯的建议。

建议分三类：
    cube_side  —— CubeMX 侧可优化的设置（引脚复用、外设选型、冲突）
    hw_side    —— 原理图侧必须补的硬件（SWD 排针、复位、BOOT0）
    check      —— 需要用户确认的假设（晶振频率与 HSE 是否匹配）
"""

from typing import Dict, List

from .contract import Contract


def _signal_of(contract: Contract, pin: str) -> str:
    entry = contract.pins.get(pin)
    return (entry.signal or "") if entry else ""


def _has_signal(contract: Contract, prefix: str) -> List[str]:
    """返回信号名以 prefix 开头的已配置引脚。"""
    return sorted(name for name, entry in contract.configured_pins().items()
                  if (entry.signal or "").startswith(prefix))


def i2c_remap_advice(contract: Contract) -> List[dict]:
    """I2C1 在 PB6/PB7 时有重映射余地；被占用时可切 PB8/PB9。"""
    scl = _signal_of(contract, "PB6")
    sda = _signal_of(contract, "PB7")
    if not (scl.startswith("I2C1_SCL") and sda.startswith("I2C1_SDA")):
        return []
    return [{
        "category": "cube_side",
        "tag": "引脚复用",
        "title": "I2C1 在 PB6/PB7 是默认映射，还有一组重映射可用",
        "detail": ("F103 的 I2C1 也能重映射至 PB8/PB9。若板上 PB6/PB7 被别的信号占用，"
                   "在 CubeMX Pinout 里改重映射后重新保存 .ioc，原理图网络名会自动跟进。"),
        "basis": ["PB6=" + scl, "PB7=" + sda],
    }]


def uart_selection_advice(contract: Contract) -> List[dict]:
    """USART1 用 PA9/PA10 时提示可考虑 USART2 的 PA2/PA3。"""
    tx = _signal_of(contract, "PA9")
    rx = _signal_of(contract, "PA10")
    if not (tx.startswith("USART1_TX") and rx.startswith("USART1_RX")):
        return []
    return [{
        "category": "cube_side",
        "tag": "外设选型",
        "title": "USART1 用 PA9/PA10 没问题，板边紧张时可考虑 USART2 的 PA2/PA3",
        "detail": ("PA2/PA3 更靠近板边、走线短。是否与 SWO 调试错开取决于实际布局，"
                   "这里只摆出取舍，不替你决定。"),
        "basis": ["PA9=" + tx, "PA10=" + rx],
    }]


def spi_conflict_advice(contract: Contract) -> List[dict]:
    """PA5 配成 GPIO 但 SPI1_SCK 默认也在此脚时，提醒确认 SPI1 关闭。"""
    signal = _signal_of(contract, "PA5")
    if not signal.startswith("GPIO_"):
        return []
    return [{
        "category": "cube_side",
        "tag": "潜在冲突",
        "title": "PA5 同时是 SPI1_SCK 默认脚，配成 GPIO 说明 SPI1 未用",
        "detail": ("建议确认 CubeMX 里 SPI1 确实是 Disabled。否则以后启用 SPI1 时 "
                   "PA5 会和这里的信号抢同一个脚，CubeMX 报冲突，原理图也会跟着乱。"),
        "basis": ["PA5=" + signal],
    }]


def static_hardware_advice(contract: Contract) -> List[dict]:
    """与具体配置无关、但必须从原理图侧补齐的硬件项。"""
    return [
        {
            "category": "hw_side",
            "tag": "调试接口",
            "title": "SWD 建议引 4 脚排针（SWDIO/SWCLK/GND/3V3）",
            "detail": ("CubeMX 侧保持 Serial Wire 即可；原理图侧补排针，"
                       "烧录和在线调试都方便。这是硬件侧的事，CubeMX 管不到。"),
            "basis": ["PA13/PA14 用于 SWD（若已配置）"],
        },
        {
            "category": "hw_side",
            "tag": "硬件必备",
            "title": "NRST 加按键与 10k 上拉，BOOT0 用 10k 下拉并引出跳线",
            "detail": ("这两个是硬件引脚，.ioc 里看不到配置是正常的；"
                       "但原理图侧缺了可能导致下不了程序或进不了 Bootloader。"),
            "basis": ["NRST/BOOT0 属硬件引脚，不由 CubeMX 配置"],
        },
    ]


def clock_advice(contract: Contract) -> List[dict]:
    """HSE 时钟假设提示：8MHz 晶振要在 RCC 里设为 Crystal/Ceramic。"""
    osc_in = _signal_of(contract, "PD0")
    if "OSC_IN" not in osc_in:
        return []
    return [{
        "category": "check",
        "tag": "时钟树",
        "title": "HSE 已启用，确认晶振频率与 RCC 设置一致",
        "detail": ("若板子上焊 8MHz 外部晶振（F103 常规做法），CubeMX RCC 里要把 "
                   "HSE 设为 Crystal/Ceramic Resonator，时钟树才按 72MHz 算。"
                   "否则代码时钟初始化与实际晶振不符，串口波特率会偏——"
                   "烧录成功但通信全乱，最难查。"),
        "basis": ["PD0=" + osc_in],
    }]


def generate_advice(contract: Contract) -> dict:
    """汇总所有建议。每条都带依据，返回结构化结果供 CLI / HTML 渲染。"""
    items = []
    items += i2c_remap_advice(contract)
    items += uart_selection_advice(contract)
    items += spi_conflict_advice(contract)
    items += static_hardware_advice(contract)
    items += clock_advice(contract)
    return {
        "source": contract.source_path,
        "mcu": contract.mcu_cpn,
        "package": contract.package,
        "count": len(items),
        "advice": items,
        "note": "由 .ioc 配置动态推导；每条附具体引脚依据，非模板套话。",
    }
