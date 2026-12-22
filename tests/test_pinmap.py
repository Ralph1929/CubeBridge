"""映射层测试：数据自洽 + 契约三重断言 + 三个坏数据用例。"""

import json
import tempfile
import unittest
from pathlib import Path

from cubebridge.contract import Contract, PinEntry
from cubebridge.errors import PinmapError
from cubebridge.ioc_parser import load_contract
from cubebridge.pinmap import PinMap

ROOT = Path(__file__).resolve().parent.parent
PINMAP = ROOT / "data" / "pinmap_f103c8t6_lqfp48.json"
S3 = ROOT / "samples" / "s3_spi_key.ioc"


def _contract_with(**pins) -> Contract:
    """构造一份最小契约，用于喂坏数据。用法：_contract_with(PA5="SPI2_SCK")"""
    contract = Contract(mcu_cpn="STM32F103C8T6", package="LQFP48",
                        cubemx_version="6.17.0", file_version="6")
    for name, signal in pins.items():
        contract.pins[name] = PinEntry(name=name, signal=signal)
    return contract


class TestPinmapData(unittest.TestCase):
    """映射表数据本身的完整性。"""

    def setUp(self):
        self.pinmap = PinMap.load(PINMAP)

    def test_pin_count_and_range(self):
        self.assertEqual(48, len(self.pinmap.pins))
        symbol_pins = sorted(pin.symbol_pin for pin in self.pinmap.pins.values())
        self.assertEqual(list(range(1, 49)), symbol_pins, "封装脚号必须是 1–48 且不重不漏")

    def test_pa5_is_pin_15(self):
        """方案里最容易崩的一条：PA5 对应封装第 15 脚。"""
        self.assertEqual(15, self.pinmap.symbol_pin_of("PA5"))
        self.assertEqual(44, self.pinmap.symbol_pin_of("BOOT0"))

    def test_kind_distribution(self):
        kinds = {}
        for pin in self.pinmap.pins.values():
            kinds[pin.kind] = kinds.get(pin.kind, 0) + 1
        self.assertEqual(9, kinds.get("power"), "VBAT/VSSA/VDDA/VSS_1..3/VDD_1..3 共 9 个电源脚")
        self.assertEqual(1, kinds.get("reset"))
        self.assertEqual(1, kinds.get("boot"))


class TestGoodContract(unittest.TestCase):
    """正常契约必须零 error。"""

    def test_s3_contract_passes(self):
        pinmap = PinMap.load(PINMAP)
        contract = load_contract(S3)
        issues = pinmap.check(contract)
        errors = [item for item in issues if item.level == "error"]
        self.assertEqual([], errors, "不应有 error：{0}".format(errors))

    def test_resolve_sorted_by_symbol_pin(self):
        pinmap = PinMap.load(PINMAP)
        bindings = pinmap.resolve(load_contract(S3))
        self.assertEqual(sorted(item.symbol_pin for item in bindings),
                         [item.symbol_pin for item in bindings])
        self.assertIn(15, [item.symbol_pin for item in bindings])


class TestBadContracts(unittest.TestCase):
    """三个坏数据用例，对应方案工作包 2 的出口判据。"""

    def setUp(self):
        self.pinmap = PinMap.load(PINMAP)

    def _error_codes(self, contract):
        return [item.code for item in self.pinmap.check(contract)
                if item.level == "error"]

    def test_unknown_pin(self):
        """用例一：脚名在映射表里不存在（拼错或超出 LQFP48）。"""
        codes = self._error_codes(_contract_with(PA20="GPIO_Output"))
        self.assertIn("PIN_UNKNOWN", codes)

    def test_signal_not_on_pin(self):
        """用例二：PA5 不支持 SPI2_SCK，必须指出可选功能。"""
        codes = self._error_codes(_contract_with(PA5="SPI2_SCK"))
        self.assertIn("SIGNAL_NOT_ON_PIN", codes)

    def test_signal_on_fixed_pin(self):
        """用例三：电源脚/VDD 不许当 GPIO 用。"""
        codes = self._error_codes(_contract_with(VDD_3="GPIO_Output"))
        self.assertIn("SIGNAL_ON_FIXED_PIN", codes)

    def test_gpio_signal_allowed_anywhere_on_io(self):
        """GPIO_Input/Output 对任意 io 脚都合法，不能误报。"""
        self.assertEqual([], self._error_codes(_contract_with(PB1="GPIO_Input")))

    def test_uncovered_peripheral_only_warns(self):
        """TIM/ADC 这类第一版不覆盖的外设，只告警不拦，避免假报错。"""
        issues = self.pinmap.check(_contract_with(PB0="TIM3_CH3"))
        codes = [item.code for item in issues]
        self.assertIn("SIGNAL_NOT_COVERED", codes)
        self.assertEqual([], [item for item in issues if item.level == "error"])


class TestBrokenPinmapFile(unittest.TestCase):
    """映射表数据被人改坏时必须立刻抛异常，不能带病跑。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmpdir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _write(self, mutate):
        data = json.loads(PINMAP.read_text(encoding="utf-8"))
        mutate(data)
        target = self.tmpdir / "broken.json"
        target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return target

    def test_duplicate_symbol_pin(self):
        def mutate(data):
            data["pins"][1]["symbol_pin"] = data["pins"][0]["symbol_pin"]
        with self.assertRaises(PinmapError):
            PinMap.load(self._write(mutate))

    def test_symbol_pin_nonpositive_rejected(self):
        """脚号必须为正整数；范围按芯片封装动态推断，但 0/负数永远非法。"""
        def mutate(d):
            d["pins"][0]["symbol_pin"] = 0
        with self.assertRaises(PinmapError):
            PinMap.load(self._write(mutate))

    def test_large_package_allowed(self):
        """LQFP100 的 100 号脚应合法——旧代码写死 (1,48) 会误拒。"""
        import json as _json
        data = _json.loads(PINMAP.read_text(encoding="utf-8"))
        first_name = data["pins"][0]["name"]

        def mutate(d):
            d["pins"][0]["symbol_pin"] = 100
        pinmap = PinMap.load(self._write(mutate))
        self.assertEqual(100, pinmap.symbol_pin_of(first_name))

    def test_illegal_kind(self):
        def mutate(data):
            data["pins"][0]["kind"] = "analog"
        with self.assertRaises(PinmapError):
            PinMap.load(self._write(mutate))


if __name__ == "__main__":
    unittest.main()
