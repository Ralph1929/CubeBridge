# CubeBridge

把 STM32CubeMX 的 `.ioc` 当唯一事实源，通过**嘉立创EDA专业版 CLI** 在 EDA 里生成原理图工程，并自动跑 DRC 与 PADS 网表对账。生成后还能反向对账：把 `.ioc` 契约与最终网表逐网络比对，形成双向闭环；并可从配置动态给出 CubeMX 优化提示。

本项目参加嘉立创EDA「AI驱动硬件开发工具生态热身赛」工具生态赛道。核心是**实质接入 `lceda-pro` CLI 与 `.eprj3` 工程数据**：所有操作都在 EDA 进程内执行官方接口，不是预设结果的演示。

## 它解决什么问题

硬件工程师在 CubeMX 里配好引脚后，还要在 EDA 里手工搜器件、摆符号、连网络、查 DRC。这一步重复、易错。CubeBridge 让这一切变成一条命令：读 `.ioc` → 建 `.eprj3` 工程 → 放器件连线 → DRC → 网表对账 → 输出结果。

## 快速开始

要求：Python 3、嘉立创EDA专业版 ≥4.1.70（CLI 能力从该版本起提供）。

```bash
git clone https://github.com/Ralph1929/CubeBridge.git
cd CubeBridge
python -m cubebridge generate samples/s2_uart_i2c.ioc --json
```

客户端不在 PATH 时指定一下：

```bash
set LCEDA_PRO_EXE=D:\lceda-pro\lceda-pro.exe     # Windows CMD
```

输出是 JSON：工程 UUID、每个网络挂了哪些脚、DRC 结果、`ok` 与 `mismatches`。退出码 0 表示网表全对、无 error，1 表示对账失败，2 表示参数或文件错误。

## CubeMX 端要做什么

不需要导出中间文件——`.ioc` 就是 CubeMX 的工程文件，Ctrl+S 存盘即可，不用 Generate Code、不用选工具链。

1. 新建工程，型号 STM32F103C8Tx，封装 LQFP48。
2. 在 Pinout 配引脚。想让某个 GPIO 出网络名，给它起 User Label（如 PA5 → `LED_RUN`）；没起名的普通 GPIO 不引出，避免满屏 `GPIO_Output`。配了 I2C/SPI/UART 会按信号名引出（如 `USART1_TX`）。
3. Ctrl+S 保存，把路径交给 `generate` 命令。

## 三个可运行测试案例

赛事要求至少 3 个。三个都是真跑 EDA CLI 的端到端测试，见 `tests/acceptance/`：

```bash
python -m cubebridge generate samples/s1_minimal.ioc --json    # 最小系统：9 网络
python -m cubebridge generate samples/s2_uart_i2c.ioc --json   # UART+I2C：12 网络
python -m cubebridge generate samples/s3_spi_key.ioc --json    # SPI+按键：14 网络
```

也可 `python tests/acceptance/run_all.py` 一键跑（连续建工程偶发卡住，遇到就逐条跑）。实测记录与判定标准见 `docs/验收案例实测记录.md`，目标验收表见 `docs/目标验收表.md`。演示视频见 `docs/demo.avi`（22 秒，展示使用场景、实际操作、运行结果）。

单元测试 69 个：`python -m unittest discover -s tests -t .`

## 双向闭环：反向对账与优化提示

生成之后还能验证配置是否被正确落实：

```bash
python -m cubebridge advice samples/s2_uart_i2c.ioc --json   # 从 .ioc 动态给出 CubeMX 优化建议
```

`generate` 的输出里含 `verification` 字段：把 `.ioc` 契约与最终网表逐网络比对，检查每个配置信号都落到了对应网络、模板网络脚数正确。退出码会同时反映生成对账与反向对账的结果——这就是立项承诺的"双向协同"，区别于普通单向转换器。

优化提示（`advice`）由配置动态推导，每条附具体引脚依据：I2C 重映射余地、USART 选型取舍、PA5 与 SPI1 潜在冲突、SWD 排针、NRST/BOOT0 硬件必备、HSE 晶振匹配。不是套模板的空话。

## 赛事信息

本项目参加嘉立创EDA「AI驱动硬件开发工具生态热身赛」工具生态赛道 · `#嘉立创EDA AI生态热身赛`

## CLI 是怎么接入的

`cubebridge/eda_cli.py` 是对 `lceda-pro` 命令行的薄封装：

- `detect()` 找客户端：环境变量 `LCEDA_PRO_EXE` > PATH > 常见安装位置 > 各盘符根目录，不写死任何机器路径。
- `check_version()` 校验版本 ≥4.1.70。
- `ensure_session()` 用 `open --headless true` 起无窗口会话，返回 sessionId。
- `invoke(code)` 用 `invoke --session <id> --ext-uuid eda --code-file xxx.js` 在 EDA 里执行 JS，调任意 `eda.*` 接口，返回 JSON 信封里的 `value`。

生成链路：`ioc_parser` 解析契约 → `pinmap` 三重断言 → `builder.build_from_ioc` 建工程/放器件/连线 → `sch_Drc.check` + `sch_Netlist.getNetlist("PADS")` 自检对账。

## 嘉立创EDA扩展（辅助入口）

仓库里还有一个官方扩展包 `dist/cubebridge-minsys_v0.1.2.eext`，用嘉立创官方 SDK 构建，装在 EDA 里后可在菜单里点选 `.ioc` 生成原理图。它是"在软件界面里用"的入口，与 CLI 工具读同一份器件表、生成结构一致。赛事达标依据是上面的 CLI 主体，扩展是补充。

扩展源码在 `extension/`，`npm ci && npm run build` 可复现构建出字节一致的包。安装与使用见 `docs/CubeBridge扩展-安装与使用.md`，界面实拍见 `docs/CubeBridge扩展-在嘉立创里的工作流程.html`。

## 能力边界

只支持 STM32F103C8T6 / LQFP48。只生成原理图，不做 PCB 布线、不做反向同步。外设只引网络名，不摆上拉、不画接口电路；不生成复位按键、BOOT0 跳线、SWD 排针完整电路。EDA 半离线状态下器件库不可用，完整出图需联网。

## 目录

```
cubebridge/     解析、映射、生成器、CLI 桥（交付主体）
tests/          46 个单测 + acceptance/ 三个端到端案例
extension/      EDA 扩展源码（辅助入口，可复现构建）
dist/           发布的 .eext 安装包
release/        自包含发布包与自检脚本
samples/        三份 .ioc 样例
data/           引脚映射表与器件 C 号注册表
docs/           验收表、实测记录、安装说明、界面实拍
```

## 开发记录

git 历史从 2026-12-09 立项起连续记录，未 squash、未 rebase，完整保留。这是赛事要求的"真实、连续开发记录"。
