"""跨系列芯片库单测：验证从 CubeMX 官方库自动解析任意 STM32。"""

import json
import tempfile
import unittest
from pathlib import Path

from cubebridge.chipdb import ChipDb, ChipInfo, parse_chip_xml, normalize_pin_name
from cubebridge.builder import minimal_template_from_chip, DEFAULT_TEMPLATE, \
    extra_nets_from_contract
from cubebridge.errors import PinmapError
from cubebridge.ioc_parser import parse_ioc
from cubebridge.pinmap import PinMap
from cubebridge.contract import Contract, PinEntry


class TestChipDiscovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = ChipDb.discover()

    def test_large_database(self):
        """库必须覆盖全系列的可定位封装，不是几十颗的样例集。

        CubeMX 共 2126 个芯片 XML；其中球位封装（BGA/WLCSP）没有数字脚号，
        无法在立创符号上按 pinNumber 定位，索引时跳过。剩下的 LQFP/QFN/TSOP
        等主流封装仍有 1200+ 颗。
        """
        self.assertGreater(len(self.db), 1000)
        self.assertGreater(self.db.skipped_count, 0)

    def test_find_f1(self):
        info = self.db.find("STM32F103C(8-B)Tx")
        self.assertIsNotNone(info)
        self.assertEqual("LQFP48", info.package)
        self.assertEqual(48, info.max_pin)

    def test_find_f4(self):
        info = self.db.find("STM32F407V(E-G)Tx")
        self.assertIsNotNone(info)
        self.assertEqual("LQFP100", info.package)
        self.assertEqual(100, info.max_pin)

    def test_find_h7(self):
        names = [n for n in self.db.names if "H743" in n and "I" in n]
        self.assertTrue(names, "库里应有 H743 系列")
        info = self.db.find(names[0])
        self.assertIsNotNone(info)
        self.assertGreater(len(info.pins), 100)

    def test_missing_returns_none(self):
        self.assertIsNone(self.db.find("STM32NOPE999XX"))

    def test_pinmap_from_chip_loadable(self):
        info = self.db.find("STM32F103C(8-B)Tx")
        pm = PinMap.load_from_dict(info.to_pinmap())
        self.assertEqual(15, pm.symbol_pin_of("PA5"))
        self.assertEqual(48, pm.symbol_pin_of("VDD_3"))

    def test_large_package_pinmap_loadable(self):
        info = self.db.find("STM32F407V(E-G)Tx")
        pm = PinMap.load_from_dict(info.to_pinmap())
        self.assertEqual(100, pm.max_pin if hasattr(pm, "max_pin") else
                         max(p.symbol_pin for p in pm.pins.values()))
        self.assertEqual(22, pm.symbol_pin_of("VDDA"))


class TestMinimalPins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = ChipDb.discover()

    def test_f1_fixed_pins(self):
        pins = self.db.find("STM32F103C(8-B)Tx").minimum_system_pins()
        self.assertEqual("PD0", pins["osc_in"])
        self.assertEqual("PD1", pins["osc_out"])
        self.assertEqual("PA13", pins["swdio"])
        self.assertEqual("PA14", pins["swclk"])
        self.assertIn("VDD_1", pins["vdd"])
        self.assertNotIn("VDDA", pins["vdd"])

    def test_f4_fixed_pins_differ(self):
        """F407 的晶振在 PH0/PH1，不是 F103 的 PD0/PD1——证明不是写死的。"""
        pins = self.db.find("STM32F407V(E-G)Tx").minimum_system_pins()
        self.assertEqual("PH0", pins["osc_in"])
        self.assertEqual("PH1", pins["osc_out"])
        self.assertEqual("PA13", pins["swdio"])
        self.assertEqual("PA14", pins["swclk"])

    def test_dynamic_template_differs_from_default(self):
        f4 = self.db.find("STM32F407V(E-G)Tx")
        tpl = minimal_template_from_chip(f4)
        self.assertNotEqual(DEFAULT_TEMPLATE.mcu_nets, tpl.mcu_nets)
        net_map = {net: pin for pin, net, _ in tpl.mcu_nets}
        self.assertEqual("PH0", net_map["OSC_IN"])
        self.assertEqual("PH1", net_map["OSC_OUT"])

    def test_dynamic_template_counts_consistent(self):
        f4 = self.db.find("STM32F407V(E-G)Tx")
        tpl = minimal_template_from_chip(f4)
        # 期望数必须等于 mcu_nets + 外围件逐条相加
        recomputed = {}
        for _, net, _ in tpl.mcu_nets:
            recomputed[net] = recomputed.get(net, 0) + 1
        for key, x, y in tpl.layout:
            for net in tpl.peripheral_nets["{0}@{1},{2}".format(key, x, y)]:
                recomputed[net] = recomputed.get(net, 0) + 1
        self.assertEqual(recomputed, tpl.expected_pin_count)

    def test_extra_nets_uses_dynamic_template(self):
        """非 F103 芯片的 OSC 脚不能被当成额外网络重复引出。"""
        f4 = self.db.find("STM32F407V(E-G)Tx")
        tpl = minimal_template_from_chip(f4)
        contract = Contract(source_path="x", mcu_cpn="STM32F407VET6",
                            mcu_name="STM32F407V(E-G)Tx", package="LQFP100")
        contract.pins["PH0"] = PinEntry(name="PH0", signal="RCC_OSC_IN")
        extras = extra_nets_from_contract(contract, tpl)
        self.assertEqual([], extras, "PH0 已在动态模板里，不应重复引出")


class TestCrossSeriesParsing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_f4_ioc_parses_without_error(self):
        """改 Mcu.Name/CPN/Package 成 F407 后解析不应报 MCU_UNSUPPORTED。"""
        sample = Path(__file__).resolve().parent.parent / "samples" / "s1_minimal.ioc"
        text = sample.read_text(encoding="utf-8")
        text = text.replace("Mcu.CPN=STM32F103C8T6", "Mcu.CPN=STM32F407VET6")
        text = text.replace("Mcu.Name=STM32F103C(8-B)Tx", "Mcu.Name=STM32F407V(E-G)Tx")
        text = text.replace("Mcu.Package=LQFP48", "Mcu.Package=LQFP100")
        target = self.dir / "f4.ioc"
        target.write_text(text, encoding="utf-8")
        contract, issues = parse_ioc(target)
        self.assertNotIn("MCU_UNSUPPORTED", [i.code for i in issues])


if __name__ == "__main__":
    unittest.main()


class TestPinResolution(unittest.TestCase):
    def test_same_name_power_pins_resolved_by_number(self):
        """F407 符号里有多个同名 VDD，必须按芯片库脚号区分，不能取第一个。"""
        from cubebridge.builder import resolve_pin_number
        # 按 F407 官方数据库的真实 VDD 脚号构造符号（符号里都叫 VDD）
        placed = {"name": "STM32F407VET6", "pins": [
            {"n": "11", "name": "VDD"},
            {"n": "19", "name": "VDD"},
            {"n": "28", "name": "VDD"},
            {"n": "50", "name": "VDD"},
            {"n": "75", "name": "VDD"},
            {"n": "100", "name": "VDD"},
            {"n": "12", "name": "PH0"},
        ]}
        from cubebridge.chipdb import ChipDb
        pm = ChipDb.discover().find("STM32F407V(E-G)Tx")
        from cubebridge.pinmap import PinMap
        pinmap = PinMap.load_from_dict(pm.to_pinmap())
        # F407 官方数据库：VDD_1=11、VDD_2=19、VDD_3=28、VDD_4=50...
        self.assertEqual("11", resolve_pin_number(placed, "VDD_1", pinmap))
        self.assertEqual("19", resolve_pin_number(placed, "VDD_2", pinmap))
        self.assertEqual("28", resolve_pin_number(placed, "VDD_3", pinmap))
        self.assertEqual("50", resolve_pin_number(placed, "VDD_4", pinmap))
        self.assertEqual("12", resolve_pin_number(placed, "PH0", pinmap))


if __name__ == "__main__":
    unittest.main()
