"""CubeMX 配置优化提示的单元测试：纯函数，不启动 EDA。"""

import unittest
from pathlib import Path

from cubebridge.advice import generate_advice
from cubebridge.contract import Contract, PinEntry
from cubebridge.ioc_parser import parse_ioc

ROOT = Path(__file__).resolve().parent.parent
S1 = ROOT / "samples" / "s1_minimal.ioc"
S2 = ROOT / "samples" / "s2_uart_i2c.ioc"
S3 = ROOT / "samples" / "s3_spi_key.ioc"


class TestGenerateAdvice(unittest.TestCase):
    def test_s2_detects_uart_i2c_and_clock(self):
        contract, _ = parse_ioc(S2)
        result = generate_advice(contract)
        tags = {item["tag"] for item in result["advice"]}
        self.assertIn("引脚复用", tags)   # I2C1 PB6/PB7
        self.assertIn("外设选型", tags)   # USART1 PA9/PA10
        self.assertIn("时钟树", tags)     # PD0/PD1 HSE
        self.assertIn("调试接口", tags)   # 静态硬件项

    def test_s2_uart_advice_has_basis(self):
        contract, _ = parse_ioc(S2)
        result = generate_advice(contract)
        uart = next(i for i in result["advice"] if i["tag"] == "外设选型")
        self.assertTrue(any("PA9" in b for b in uart["basis"]))
        self.assertTrue(any("PA10" in b for b in uart["basis"]))

    def test_spi_conflict_advice_for_gpio_on_pa5(self):
        # 构造 PA5=GPIO_Output 的契约，应触发 SPI1 冲突提示
        contract = Contract(source_path="synthetic.ioc", pins={
            "PA5": PinEntry(name="PA5", signal="GPIO_Output", label="LED_RUN"),
        })
        result = generate_advice(contract)
        tags = [i["tag"] for i in result["advice"]]
        self.assertIn("潜在冲突", tags)

    def test_no_uart_advice_when_unconfigured(self):
        contract = Contract(pins={"PA0": PinEntry(name="PA0", signal="GPIO_Input")})
        result = generate_advice(contract)
        tags = {i["tag"] for i in result["advice"]}
        self.assertNotIn("外设选型", tags)

    def test_every_advice_has_basis(self):
        contract, _ = parse_ioc(S2)
        result = generate_advice(contract)
        for item in result["advice"]:
            self.assertTrue(item["basis"], "建议缺依据：" + item["title"])
            self.assertIn("category", item)
            self.assertIn(item["category"], ("cube_side", "hw_side", "check"))


if __name__ == "__main__":
    unittest.main()
