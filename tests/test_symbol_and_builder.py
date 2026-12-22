"""符号核对与生成器纯函数测试。

这两块都是 2026-12-09 拿真实 EDA 实测数据才定下来的：
符号引脚名带后缀、引脚坐标是绝对值、导线只走正交。
它们不调命令行，纯数据进出，可以直接跑。
"""

import json
import tempfile
import unittest
from pathlib import Path

from cubebridge.builder import (
    Builder, Parts, ascii_friendly_name, compute_expected_pin_count,
    net_kind_of, pick_pin, MINIMAL_MCU_NETS, MINIMAL_LAYOUT,
    MINIMAL_PERIPHERAL_NETS, MINIMAL_EXPECTED_PIN_COUNT,
)
from cubebridge.eda_cli import _extract_json
from cubebridge.errors import EdaCliError, GenerateError, PinmapError
from cubebridge.pinmap import PinMap, normalize_symbol_pin_name

ROOT = Path(__file__).resolve().parent.parent
PINMAP = ROOT / "data" / "pinmap_f103c8t6_lqfp48.json"
PARTS = ROOT / "data" / "parts_f103c8t6.json"


class TestNormalizePinName(unittest.TestCase):
    """立创符号的引脚名规范化。"""

    def test_strip_function_suffix(self):
        self.assertEqual("PC13", normalize_symbol_pin_name("PC13-TAMPER-RTC"))
        self.assertEqual("PC14", normalize_symbol_pin_name("PC14-OSC32_IN"))
        self.assertEqual("PD0", normalize_symbol_pin_name("PD0-OSC_IN"))

    def test_plain_name_untouched(self):
        self.assertEqual("PA5", normalize_symbol_pin_name("PA5"))

    def test_empty_and_lowercase(self):
        self.assertEqual("", normalize_symbol_pin_name(""))
        self.assertEqual("PA5", normalize_symbol_pin_name(" pa5 "))


class TestVerifyAgainstSymbol(unittest.TestCase):
    """拿真实符号引脚清单核对映射表。"""

    def setUp(self):
        self.pinmap = PinMap.load(PINMAP)

    def _good_symbol(self):
        """按映射表造一份"对的"符号引脚清单，PA5 放 15 号。"""
        return [{"pinNumber": str(pin.symbol_pin), "pinName": name}
                for name, pin in self.pinmap.pins.items()]

    def test_good_symbol_passes(self):
        self.assertEqual([], self.pinmap.verify_against_symbol(self._good_symbol()))

    def test_suffixed_symbol_name_still_matches(self):
        """符号里叫 PC13-TAMPER-RTC，映射表写 PC13，必须能对上。"""
        pins = self._good_symbol()
        for item in pins:
            if item["pinName"] == "PC13":
                item["pinName"] = "PC13-TAMPER-RTC"
            if item["pinName"] == "PC14":
                item["pinName"] = "PC14-OSC32_IN"
        self.assertEqual([], self.pinmap.verify_against_symbol(pins))

    def test_number_mismatch_reported(self):
        pins = self._good_symbol()
        for item in pins:
            if item["pinName"] == "PA5":
                item["pinNumber"] = "16"
        issues = self.pinmap.verify_against_symbol(pins)
        codes = [i.code for i in issues if i.level == "error"]
        self.assertIn("SYMBOL_PIN_MISMATCH", codes)

    def test_duplicated_symbol_pin_reported(self):
        pins = self._good_symbol()
        pins.append({"pinNumber": "99", "pinName": "PA5"})
        codes = [i.code for i in self.pinmap.verify_against_symbol(pins)]
        self.assertIn("SYMBOL_PIN_DUPLICATED", codes)

    def test_unknown_symbol_pin_reported(self):
        pins = self._good_symbol()
        pins.append({"pinNumber": "50", "pinName": "PZ9"})
        codes = [i.code for i in self.pinmap.verify_against_symbol(pins)]
        self.assertIn("SYMBOL_PIN_UNMAPPED", codes)

    def test_missing_pin_reported(self):
        pins = [p for p in self._good_symbol() if p["pinName"] != "PA5"]
        codes = [i.code for i in self.pinmap.verify_against_symbol(pins)]
        self.assertIn("PINMAP_ENTRY_ABSENT_IN_SYMBOL", codes)

    def test_lookup_symbol_pin_by_raw_name(self):
        """PC13 在 LQFP48 上是 2 号脚（实测符号 pinNumber 也是 2），不是 13。"""
        self.assertEqual(2, self.pinmap.lookup_symbol_pin("PC13-TAMPER-RTC").symbol_pin)

    def test_lookup_unknown_raises(self):
        with self.assertRaises(PinmapError):
            self.pinmap.lookup_symbol_pin("PZ9")


class TestParts(unittest.TestCase):
    """器件注册表。"""

    def test_load_real_registry(self):
        parts = Parts.load(PARTS)
        self.assertEqual("STM32F103C8T6", parts.chip)
        self.assertEqual("C8734", parts.get("mcu").cnum)
        self.assertEqual("C25804", parts.get("res_10k").cnum)

    def test_bad_cnum_rejected(self):
        data = {"chip": "X", "parts": {"bad": {"cnum": "8734"}}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "parts.json"
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(GenerateError):
                Parts.load(path)

    def test_missing_key_raises(self):
        parts = Parts.load(PARTS)
        with self.assertRaises(GenerateError):
            parts.get("not_exist")


class TestPickPin(unittest.TestCase):
    """按规范化脚名在器件引脚里找脚号。"""

    def test_find_by_plain_name(self):
        placed = {"name": "STM32F103C8T6", "pins": [
            {"n": "1", "name": "VBAT"},
            {"n": "15", "name": "PA5"},
        ]}
        self.assertEqual("15", pick_pin(placed, "PA5"))

    def test_find_by_suffixed_symbol_name(self):
        placed = {"name": "STM32F103C8T6", "pins": [
            {"n": "3", "name": "PC14-OSC32_IN"},
            {"n": "5", "name": "PD0-OSC_IN"},
        ]}
        self.assertEqual("5", pick_pin(placed, "PD0"))

    def test_missing_pin_raises_with_pin_list(self):
        placed = {"name": "R", "pins": [{"n": "1", "name": "1"}]}
        with self.assertRaises(GenerateError) as ctx:
            pick_pin(placed, "PA5")
        self.assertIn("PA5", str(ctx.exception))


class TestNetKind(unittest.TestCase):
    """网络名到标识形式的映射。"""

    def test_power_and_ground(self):
        self.assertEqual("power", net_kind_of("3V3"))
        self.assertEqual("ground", net_kind_of("GND"))
        self.assertEqual("port", net_kind_of("NRST"))


class TestBuilderGuards(unittest.TestCase):
    """生成器的入口守卫，不启动任何进程。"""

    def test_place_without_parts_raises(self):
        builder = Builder(cli=None)
        with self.assertRaises(GenerateError):
            builder.place("mcu", 0, 0)

    def test_bad_net_kind_raises(self):
        builder = Builder(cli=None)
        builder.parts = Parts.load(PARTS)
        with self.assertRaises(GenerateError):
            builder.attach_net("pid", "1", "NET", "wrong")


class TestAsciiFriendlyName(unittest.TestCase):
    """工程显示名兜底：中文名会让 createProject 卡死，必须转成 ASCII 再下发。"""

    def test_chinese_name_becomes_ascii(self):
        self.assertEqual("CubeBridge", ascii_friendly_name("CubeBridge 最小系统"))

    def test_ascii_name_kept(self):
        self.assertEqual("CubeBridge S1", ascii_friendly_name("CubeBridge S1"))

    def test_all_chinese_falls_back(self):
        self.assertEqual("CubeBridge", ascii_friendly_name("最小系统"))


class TestMinimalTemplate(unittest.TestCase):
    """最小系统模板完整性：ADC 供电、去耦数量、布局与网络表自洽。"""

    def test_vdda_vssa_connected(self):
        """VDDA/VSSA 必须接入，否则 ADC 供电悬空（ERC 不一定报 error）。"""
        nets = {name: (net, kind) for name, net, kind in MINIMAL_MCU_NETS}
        self.assertEqual(("3V3", "power"), nets.get("VDDA"))
        self.assertEqual(("GND", "ground"), nets.get("VSSA"))

    def test_four_vdd_decoupling_caps(self):
        """VBAT/VDD_1/2/3 + VDDA 五个供电脚，至少四只去耦（VDD 每脚一只）。"""
        caps = [key for key, _, _ in MINIMAL_LAYOUT if key == "cap_100n"]
        self.assertGreaterEqual(len(caps), 4)

    def test_every_layout_slot_has_nets(self):
        """每个摆放的器件都要有对应的网络定义，否则生成时会 KeyError。"""
        for key, x, y in MINIMAL_LAYOUT:
            slot = "{0}@{1},{2}".format(key, x, y)
            self.assertIn(slot, MINIMAL_PERIPHERAL_NETS, "缺网络定义：" + slot)
        for slot in MINIMAL_PERIPHERAL_NETS:
            self.assertTrue(any(
                "{0}@{1},{2}".format(k, x, y) == slot for k, x, y in MINIMAL_LAYOUT),
                "孤立的网络定义：" + slot)

    def test_expected_count_matches_computation(self):
        """期望引脚数必须是算出来的，不是写死的旧数字。"""
        computed = compute_expected_pin_count(
            MINIMAL_MCU_NETS, MINIMAL_LAYOUT, MINIMAL_PERIPHERAL_NETS)
        self.assertEqual(computed, MINIMAL_EXPECTED_PIN_COUNT)
        # 3V3: VBAT/VDD_1/2/3/VDDA(5) + NRST 上拉(1) + 四只去耦(4) = 10
        self.assertEqual(10, computed["3V3"])
        # GND: VSS_1/2/3/VSSA(4) + BOOT0 下拉(1) + 四只去耦(4) + 两只负载电容(2) = 11
        self.assertEqual(11, computed["GND"])


class TestExtractJson(unittest.TestCase):
    """CLI 输出里抠 JSON 信封。"""

    def test_skip_electron_noise(self):
        text = '\n[1209/182226.724:ERROR:electron:485] Most NODE_OPTIONs\n{"ok":true,"value":{"a":1}}\n'
        self.assertEqual({"ok": True, "value": {"a": 1}}, _extract_json(text))

    def test_no_json_raises(self):
        with self.assertRaises(EdaCliError):
            _extract_json("命令行没有输出 JSON")

    def test_empty_raises(self):
        with self.assertRaises(EdaCliError):
            _extract_json("")


if __name__ == "__main__":
    unittest.main()
