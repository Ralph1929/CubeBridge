"""解析层测试：三份样例 + 五类坏数据。"""

import tempfile
import unittest
from pathlib import Path

from cubebridge.errors import IocFormatError
from cubebridge.ioc_parser import load_contract, parse_ioc

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
S1 = SAMPLES / "s1_minimal.ioc"
S2 = SAMPLES / "s2_uart_i2c.ioc"
S3 = SAMPLES / "s3_spi_key.ioc"


def _rewrite(tmpdir: Path, source: Path, old: str, new: str) -> Path:
    """把样例里某一行替换掉，生成一份用于测试坏数据的临时文件。"""
    text = source.read_text(encoding="utf-8")
    assert old in text, "样例里没有 {0}，测试用例失效".format(old)
    target = tmpdir / "bad.ioc"
    target.write_text(text.replace(old, new), encoding="utf-8")
    return target


class TestGoodSamples(unittest.TestCase):
    """三份正常样例必须全部解析通过，且脚数与声明一致。"""

    def test_three_samples_parse(self):
        # 声明数里含 VP_SYS_VS_Systick 这类虚拟条目，契约表只收真实脚位，故各少 1
        expected = {S1: 6, S2: 8, S3: 10}
        for path, pin_count in expected.items():
            with self.subTest(path=path.name):
                contract, issues = parse_ioc(path)
                errors = [item for item in issues if item.level == "error"]
                self.assertEqual([], errors, "不应有 error：{0}".format(errors))
                self.assertEqual(pin_count, len(contract.pins))
                self.assertEqual("STM32F103C8T6", contract.mcu_cpn)
                self.assertEqual("LQFP48", contract.package)

    def test_s3_pin_details(self):
        contract = load_contract(S3)
        self.assertEqual("SPI1_SCK", contract.pins["PA5"].signal)
        self.assertEqual("SPI1_CS_FLASH", contract.pins["PA4"].label)
        self.assertEqual("GPIO_Input", contract.pins["PB0"].signal)
        self.assertEqual("Full_Duplex_Master", contract.pins["PA6"].mode)

    def test_configured_pins_count(self):
        contract = load_contract(S3)
        self.assertEqual(10, len(contract.pins))
        self.assertEqual(10, len(contract.configured_pins()))


class TestBadSamples(unittest.TestCase):
    """五类坏数据必须被拦住，且给出对应的问题码。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmpdir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _codes(self, path: Path):
        _, issues = parse_ioc(path)
        return [item.code for item in issues]

    def test_file_version_rejected(self):
        """结构版本不是 6，直接拒绝，不能硬解析。"""
        bad = _rewrite(self.tmpdir, S1, "File.Version=6", "File.Version=5")
        self.assertIn("FILE_VERSION", self._codes(bad))
        with self.assertRaises(IocFormatError):
            load_contract(bad)

    def test_pin_count_mismatch(self):
        """Mcu.PinNb 声明数与实际条目数不符，按截断处理。"""
        bad = _rewrite(self.tmpdir, S1, "Mcu.PinNb=7", "Mcu.PinNb=8")
        self.assertIn("COUNT_MISMATCH", self._codes(bad))

    def test_unsupported_chip(self):
        """Mcu.Name 不在 CubeMX 芯片库里要报错。

        2026-12-22 起支持范围改为查库（2126 颗全系列），旧的 CPN 白名单已移除：
        仅改 CPN 不再报错（F407 是库内芯片），必须改 Mcu.Name 成库里没有的名字。
        """
        bad = _rewrite(self.tmpdir, S1, "Mcu.Name=STM32F103C(8-B)Tx",
                       "Mcu.Name=STM32NOPE999XX")
        self.assertIn("MCU_UNSUPPORTED", self._codes(bad))

    def test_other_family_chip_passes(self):
        """换一颗F4芯片（CPN 与 Name 都改）应通过——证明不再锁死 F103。"""
        bad = _rewrite(self.tmpdir, S1, "Mcu.CPN=STM32F103C8T6", "Mcu.CPN=STM32F407VET6")
        bad = _rewrite(self.tmpdir, bad, "Mcu.Name=STM32F103C(8-B)Tx",
                       "Mcu.Name=STM32F407V(E-G)Tx")
        self.assertNotIn("MCU_UNSUPPORTED", self._codes(bad))

    def test_package_follows_chip_db(self):
        """封装由芯片库决定，.ioc 里的 Package 字段不再做白名单拦截。"""
        bad = _rewrite(self.tmpdir, S1, "Mcu.Package=LQFP48", "Mcu.Package=LQFP64")
        self.assertNotIn("PACKAGE_UNSUPPORTED", self._codes(bad))

    def test_unverified_cubemx_version_is_warning(self):
        """白名单外的 CubeMX 版本只告警，不硬拒——这是 2026-12-09 确认的口径。"""
        bad = _rewrite(self.tmpdir, S1, "MxCube.Version=6.17.0", "MxCube.Version=6.12.0")
        contract, issues = parse_ioc(bad)
        codes = [item.code for item in issues]
        self.assertIn("CUBEMX_VERSION_UNVERIFIED", codes)
        self.assertEqual([], [item for item in issues if item.level == "error"])
        self.assertEqual("6.12.0", contract.cubemx_version)

    def test_gbk_encoded_file(self):
        """历史文件可能是 GBK，读取要容错，不能一上来就崩。"""
        gbk = self.tmpdir / "gbk.ioc"
        gbk.write_bytes(S1.read_text(encoding="utf-8").encode("gbk"))
        contract = load_contract(gbk)
        self.assertEqual("STM32F103C8T6", contract.mcu_cpn)

    def test_missing_file(self):
        """路径不存在抛我们自己的异常，不抛裸 FileNotFoundError。"""
        with self.assertRaises(IocFormatError):
            load_contract(self.tmpdir / "不存在.ioc")


if __name__ == "__main__":
    unittest.main()
