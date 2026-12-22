"""反向一致性检查的单元测试：纯函数，不启动 EDA。

验证三件事：
1. .ioc 契约 → 期望网络表的映射规则与生成器一致
2. main.h 的引脚宏能被正确解析并与契约交叉校验
3. 网表对账能抓出缺网络、脚数不符两类问题
"""

import unittest
from pathlib import Path

from cubebridge.contract import Contract, PinEntry
from cubebridge.ioc_parser import parse_ioc
from cubebridge.pinmap import PinMap
from cubebridge.verification import (
    compare_contract_to_netlist, compare_main_h_to_contract,
    expected_signal_bindings, parse_gpio_location, parse_main_h,
)

ROOT = Path(__file__).resolve().parent.parent
S2 = ROOT / "samples" / "s2_uart_i2c.ioc"
PINMAP = ROOT / "data" / "pinmap_f103c8t6_lqfp48.json"


class TestParseGpioLocation(unittest.TestCase):
    def test_normal(self):
        self.assertEqual("PA5", parse_gpio_location("GPIOA.5"))
        self.assertEqual("PB6", parse_gpio_location("GPIOB.6"))

    def test_invalid(self):
        self.assertIsNone(parse_gpio_location("not a gpio"))
        self.assertIsNone(parse_gpio_location(""))
        self.assertIsNone(parse_gpio_location("GPIOA"))


class TestParseMainH(unittest.TestCase):
    SAMPLE = """
#define LED_RUN_Pin GPIO_PIN_5
#define LED_RUN_GPIO_Port GPIOA
#define USART1_TX_Pin GPIO_PIN_9
#define USART1_TX_GPIO_Port GPIOA
#define BAUD_RATE 115200
"""

    def test_paired_macros(self):
        result = parse_main_h(self.SAMPLE)
        self.assertEqual({"LED_RUN": "GPIOA.5", "USART1_TX": "GPIOA.9"}, result)

    def test_ignores_unpaired(self):
        text = "#define LONE_Pin GPIO_PIN_3\n"
        self.assertEqual({}, parse_main_h(text))


class TestExpectedBindings(unittest.TestCase):
    def test_label_preferred_over_signal(self):
        contract = Contract(pins={
            "PA5": PinEntry(name="PA5", signal="GPIO_Output", label="LED_RUN"),
            "PA9": PinEntry(name="PA9", signal="USART1_TX"),
        })
        result = expected_signal_bindings(contract, PinMap.load(PINMAP))
        self.assertEqual("LED_RUN", next(iter(result)))
        self.assertIn("USART1_TX", result)

    def test_unconfigured_pins_ignored(self):
        contract = Contract(pins={"PA0": PinEntry(name="PA0")})
        self.assertEqual({}, expected_signal_bindings(contract, PinMap.load(PINMAP)))


class TestCompareContractToNetlist(unittest.TestCase):
    def setUp(self):
        self.contract, _ = parse_ioc(S2)
        self.pinmap = PinMap.load(PINMAP)
        self.expected_counts = {"3V3": 10, "GND": 11, "NRST": 2, "BOOT0": 2}

    def _full_nets(self, override=None):
        nets = {
            "3V3": ["U1.1"] * 10, "GND": ["U1.23"] * 11,
            "NRST": ["U1.7", "R1.1"], "BOOT0": ["U1.44", "R2.1"],
            "OSC_IN": ["U1.5", "X1.1", "C1.1"],
            "OSC_OUT": ["U1.6", "X1.2", "C2.1"],
            "SWDIO": ["U1.34"], "SWCLK": ["U1.37"],
            "USART1_TX": ["U1.30"], "USART1_RX": ["U1.31"],
            "I2C1_SCL": ["U1.42"], "I2C1_SDA": ["U1.43"],
        }
        if override:
            nets.update(override)
        return nets

    def test_all_present_passes(self):
        result = compare_contract_to_netlist(
            self.contract, self.pinmap, self._full_nets(), self.expected_counts)
        self.assertTrue(result["ok"], result)
        self.assertGreaterEqual(result["checked"], 8)

    def test_missing_signal_detected(self):
        nets = self._full_nets()
        del nets["USART1_TX"]
        result = compare_contract_to_netlist(
            self.contract, self.pinmap, nets, self.expected_counts)
        self.assertFalse(result["ok"])
        self.assertIn("USART1_TX", result["missing"])

    def test_wrong_pin_count_detected(self):
        result = compare_contract_to_netlist(
            self.contract, self.pinmap,
            self._full_nets({"3V3": ["U1.1"] * 9}), self.expected_counts)
        self.assertFalse(result["ok"])
        self.assertTrue(any(m.get("net") == "3V3" for m in result["mismatches"]))


class TestCompareMainHToContract(unittest.TestCase):
    def test_matching_signals(self):
        contract, _ = parse_ioc(S2)
        # s2 里 PA9=USART1_TX、PB6=I2C1_SCL，宏名用真实信号名
        bindings = {"USART1_TX": "GPIOA.9", "I2C1_SCL": "GPIOB.6"}
        result = compare_main_h_to_contract(contract, bindings, PinMap.load(PINMAP))
        self.assertTrue(result["ok"], result)
        self.assertEqual(2, len(result["matched"]))

    def test_mismatched_signal_detected(self):
        contract, _ = parse_ioc(S2)
        bindings = {"WRONG_NAME": "GPIOA.9"}
        result = compare_main_h_to_contract(contract, bindings, PinMap.load(PINMAP))
        self.assertFalse(result["ok"])
        self.assertEqual("WRONG_NAME", result["mismatches"][0]["macro"])


if __name__ == "__main__":
    unittest.main()
