# CubeBridge

把 STM32CubeMX 的 `.ioc` 当唯一事实源，自动在嘉立创EDA生成可打样的原理图，并用网表与 `main.h` 反向校验引脚。

第一版只做 STM32F103C8T6 / LQFP48，只做原理图，不做 PCB 布线，不做反向同步。

## 当前进度

工作包 0（环境与可行性验证）**未通过**：本机立创EDA专业版是 2.2.42.2，没有 CLI，需要装到 4.1.70+。探测明细见 `docs/cli-notes.md`。

已完成并自测通过：工作包 1（解析层）、工作包 2（映射层）。

未开始：工作包 3 起（最小系统生成、外设模板、三验闭环、BOM、文档）。这些依赖工作包 0 的结论。

## 用法

```bash
python -m cubebridge parse samples/s3_spi_key.ioc          # 看引脚契约表
python -m cubebridge check samples/s3_spi_key.ioc          # 契约 + 映射三重断言
python -m cubebridge check samples/s3_spi_key.ioc --json    # 机器可读输出
python -m unittest discover -s tests -t .                   # 跑测试
```

退出码：0 通过，1 有 error 级问题，2 参数或文件错误。

## 目录

```
cubebridge/     源码：contract 契约表 / ioc_parser 解析层 / pinmap 映射层 / __main__ 命令行
data/           映射表数据（封装脚号为准，symbol_pin 标记 assumed，待符号库核实）
samples/        三份手写 .ioc 样例（不是 CubeMX 导出物，拿到真实文件后必须复验）
tests/          23 个用例：正常样例 + 五类坏 .ioc + 三个坏契约 + 三份坏映射表
docs/           cli-notes 实测记录
```

## 两条硬规矩

1. 解析器不猜：`File.Version` 不是 6 直接拒绝；`Mcu.PinNb` 与实际条目数不符按截断处理报错。CubeMX 版本走白名单，白名单外只告警。
2. 映射不糊：脚名查不到、脚号重复、信号不在该脚复用表里，一律 error 并中止，不产出"看起来像对的"结果。
