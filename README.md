# CubeBridge

把 STM32CubeMX 的 `.ioc` 当唯一事实源，以**嘉立创EDA专业版官方扩展（`.eext`）**为主体：在 EDA 界面里点菜单选 `.ioc`，全部逻辑跑在 EDA 进程内，用 `eda.*` 接口一次完成原理图生成、DRC 与 PADS 网表对账，再导入 PCB、设 4 层铜、生成板框、自动布局、四层自动布线、铺 GND/3V3 内电层、跑 PCB DRC 并保存，最后弹出双段结论。CLI 与 Python 生成器仅作开发期批量验证与全系列芯片适配研究使用，不是交付主体。

本项目参加嘉立创EDA「AI驱动硬件开发工具生态热身赛」工具生态赛道。核心是**完全基于嘉立创EDA扩展体系**：从菜单到图元全部在 EDA 进程内完成，不是预设结果的演示，也不依赖外部程序落图。

## 它解决什么问题

硬件工程师在 CubeMX 里配好引脚后，还要在 EDA 里手工搜器件、摆符号、连网络、查 DRC，再转 PCB、画板框、布局布线。这一整条链路重复、易错。CubeBridge 把它做成 EDA 里的一个菜单：选 `.ioc` → 原理图出图与对账 → 导入 PCB → 板框/布局/布线/PCB DRC → 弹结果，直接得到可生产的 PCB。

## 快速开始（主体：EDA 扩展）

要求：嘉立创EDA专业版 ≥3.2.0（实测 4.1.126）。

1. 打开 **高级 → 扩展管理器 → 导入**，选择 `dist/cubebridge-minsys_v0.1.8.eext`。
2. 在「已安装」里打开 CubeBridge 的 **权限/配置**，勾选 **「允许外部交互」** 与 **「显示在顶部菜单」**。
3. 在顶部 **设置(I) → CubeBridge → 从 .ioc 生成最小系统…**，选 CubeMX 保存的 `.ioc`。
4. 菜单一次跑完原理图与 PCB；弹窗给出器件数、网络数、PADS 网表对照、原理图 DRC、PCB 走线/飞线/PCB DRC 与 `.ioc` 额外信号映射；画布自动切到 PCB1 并缩放到板框，按 `K` 可再适应全图。

实测（`samples/s1_minimal.ioc`，2026-12-23 全新空工程内一键运行）：
- 原理图：8 个器件、9 个网络、PADS 网表全部一致、DRC 13 条 warning（0 error）、`PA5→LED_RUN` 落实
- PCB（**4 层板**：Top / Inner1 GND 内电层 / Inner2 3V3 内电层 / Bottom）：板框 1 个、8 个器件、76 段四层走线（顶 59 / 底 1 / 内层1 8 / 内层2 8）、11 个过孔、双层实心铺铜均已填充、剩余飞线 **0 条**、PCB DRC **通过（0 条违规）**

### 开发期验证入口（辅助）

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

单元测试 85 个：`python -m unittest discover -s tests -t .`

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

## 嘉立创EDA扩展（交付主体）

交付主体是官方扩展包 `dist/cubebridge-minsys_v0.1.8.eext`，用嘉立创官方 `easyeda-api-sdk` 构建，全部逻辑在 `extension/src/index.ts` 内，通过 `eda.sch_PrimitiveComponent` / `eda.sch_PrimitiveWire` / `eda.sch_Drc` / `eda.sch_Netlist` / `eda.sys_FileSystem` 完成原理图，再由 `eda.pcb_Document.importChanges` / `autoLayout` / `eda.pcb_Layer.setTheNumberOfCopperLayers(4)` / `autoRouting`（四层）/ `eda.pcb_PrimitivePour`（Inner1 GND、Inner2 3V3 实心内电层）/ `eda.pcb_PrimitiveVia`（GND 平面锚定过孔）/ `eda.pcb_PrimitivePolyline`（板框层 11）/ `eda.pcb_Drc` 完成 4 层 PCB，不调用外部程序、不直接改写 `.eprj3` 文件。

菜单入口：**设置(I) → 更多(⌄) → CubeBridge**，包含「从 .ioc 生成最小系统…」「按 .ioc 路径生成…」「关于 CubeBridge」。

`npm ci && npm run build` 可复现构建。安装与使用见 `docs/CubeBridge扩展-安装与使用.md`，界面实拍见 `docs/CubeBridge扩展-在嘉立创里的工作流程.html`。扩展 v0.1.8 已在 4.1.126 可见窗口中一键跑通原理图 + 4 层 PCB（见上文实测数据）。

## 芯片支持（全系列自动适配）

从 **STM32CubeMX 官方数据库**自动读取芯片信息，不是手工建表：`.ioc` 里的 `Mcu.Name` 直接对应 `db/mcu/*.xml` 文件名，解析 `<Pin Position Type>` 与 `<Signal>` 后动态生成引脚映射表和最小系统模板。

- 本机实测 CubeMX 数据库含 **2126 颗** STM32，其中 **1229 颗**有数字脚号、可直接生成（LQFP/QFN/TSSOP 等主流封装）；894 颗 BGA/WLCSP 球位封装因脚号是 `A1/B2` 形式、无法在符号上按 pinNumber 定位，明确跳过。
- 已实测跨系列：F103C8T6(LQFP48) → F407VET6(LQFP100) 真机生成全通过；G0/L4/F7 的固定脚（晶振/SWD）也按官方库正确反查。
- 换芯片只需在 `.ioc` 里选好型号，并提供该芯片的器件注册表（`--parts`，含立创 C 号）；**C 号属于采购属性，不猜测**。

```bash
# 用 F407 器件表生成（样例）
python -m cubebridge generate samples/s4_f407vg.ioc \
  --parts data/parts_f407vet6.json --friendly CubeBridgeF407 --json
```

## 能力边界

扩展主体覆盖原理图 + 4 层 PCB 自动布局布线与双内电层铺铜，不做反向同步；PCB 端生成闭合板框、4 层铜、Inner1 GND / Inner2 3V3 内电层与自动布线，但不含生产工艺参数（板厚、叠层材料、阻抗、拼板）定制设定，交付前仍需按实际机箱和工艺复核。外设只引网络名，不摆上拉、不画排针/接口电路，因此外设信号在 PCB 上是单端网络（无需走线，不算 DRC 违规）。BGA/WLCSP 球位封装不支持；部分立创符号隐藏电源脚（如 F407），这类脚靠符号的隐式电源网络，不在图上显式连接。EDA 半离线状态下器件库不可用，完整出图需联网。开发期 CLI 的全系列适配需设置 `STM32CUBEMX_PATH` 指向 CubeMX 安装目录（或自动探测常见位置）；库不可用时退回 F103 默认模板。

## 目录

```
cubebridge/     解析、映射、生成器、CLI 桥；chipdb.py 读 CubeMX 官方库（全系列数据源）
tests/          85 个单测（含跨系列）+ acceptance/ 三个端到端案例
extension/       EDA 扩展源码（交付主体，可复现构建 .eext）
dist/           发布的 .eext 安装包
release/        自包含发布包与自检脚本
samples/        四份 .ioc 样例（含 F407 跨系列）
data/           引脚映射表与器件 C 号注册表（含 F407）
docs/           验收表、实测记录、安装说明、界面实拍
```

## 开发记录

git 历史从 2026-12-09 立项起连续记录，未 squash、未 rebase，完整保留。这是赛事要求的"真实、连续开发记录"。
