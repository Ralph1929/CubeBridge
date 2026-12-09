# CubeBridge

把 STM32CubeMX 的 `.ioc` 当唯一事实源，自动在嘉立创EDA生成可打样的原理图，并用网表与 `main.h` 反向校验引脚。

第一版只做 STM32F103C8T6 / LQFP48，只做原理图，不做 PCB 布线，不做反向同步。

## 当前进度

工作包 0（环境与可行性验证）**已通过**。2026-12-09 18:22 把专业版 4.1.126 装到 `D:\lceda-pro`（版本信息读自 exe 的 FileVersion），七连试探全部跑通：建工程、搜 C 号、放符号、连线、跑 ERC、导网表。实测明细与踩到的坑写在 `docs/cli-notes.md` 第八、九节。

已完成并自测通过：工作包 1（解析层）、工作包 2（映射层）、工作包 3 的一半（最小系统生成 + 网表对账）。

未开始：复位按键电路、五外设模板（UART/I2C/SPI/按键/LED）、三验闭环的另两验（BOM 与 `main.h` 反查）、真实 `.ioc` 端到端联调。

## 用法

```bash
python -m cubebridge parse samples/s3_spi_key.ioc          # 看引脚契约表
python -m cubebridge check samples/s3_spi_key.ioc          # 契约 + 映射三重断言
python -m cubebridge check samples/s3_spi_key.ioc --json    # 机器可读输出
python -m cubebridge minimal                                # 生成最小系统，跑 ERC 与网表对账
python -m unittest discover -s tests -t .                   # 跑测试
```

`minimal` 会自己起一个无窗口的 EDA 会话，生成完把服务关掉，不留窗口。要指定工程名用 `--name`，要指定 EDA 路径用 `--eda`。

退出码：0 通过，1 有 error 级问题或网表对不上，2 参数或文件错误。

## 目录

```
cubebridge/     contract 契约表 / ioc_parser 解析层 / pinmap 映射层
                eda_cli 命令行桥 / builder 生成器 / __main__ 命令行
data/           pinmap 映射表（symbol_pin 已按实测改成 verified）+ parts 器件 C 号注册表
samples/        三份手写 .ioc 样例（不是 CubeMX 导出物，拿到真实文件后必须复验）
tests/          46 个用例：正常样例 + 坏 .ioc + 坏契约 + 坏映射表 + 符号核对 + 生成器守卫
docs/           cli-notes 实测记录
out/            生成结果留档（最小系统的 .esch2 与网表对账说明）
tools/probe/    七连试探用的 JS 探针，按序号排列，可直接复现
```

## 四条硬规矩

1. 解析器不猜：`File.Version` 不是 6 直接拒绝；`Mcu.PinNb` 与实际条目数不符按截断处理报错。CubeMX 版本走白名单，白名单外只告警。
2. 映射不糊：脚名查不到、脚号重复、信号不在该脚复用表里，一律 error 并中止，不产出"看起来像对的"结果。
3. 符号要对：拿到真实符号后，脚号必须与映射表逐条相等，脚名允许带功能后缀（`PC13-TAMPER-RTC` 视作 `PC13`），对不上就报，不将就。
4. 走线不赌：不画长线，靠网络端口连接。实测导线在同高度横穿另一列引脚会自动生成连接点，长线极易误连。

## 生成结果长什么样

`python -m cubebridge minimal` 生成的一页原理图：一颗 STM32F103C8T6 加两只 10k、两只 100nF、一只 8MHz 晶振、两只 22pF。电源与地走电源/地标识，NRST、BOOT0、OSC、SWD 走网络端口。生成后自动导 PADS 网表，逐个网络比对脚数，八个网络全对才算通过。留档见 `out/minimal-system/`。
