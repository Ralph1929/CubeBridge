# CubeBridge

把 STM32CubeMX 的 `.ioc` 当唯一事实源，在嘉立创EDA专业版里直接生成 STM32F103C8T6 最小系统原理图，自动跑 DRC 并用网表对账。

交付物是一个 **嘉立创EDA官方扩展包**（`.eext`），运行在 EDA 进程内，调官方 `eda.*` 接口，不需要 Python、不启动外部程序、不依赖某台特定电脑。任何人拿到源码都能用两条命令重新构建出同一个包。

## 三分钟上手（拿到包就能用）

1. 打开嘉立创EDA专业版（3.2.0 及以上；本机验证版本 4.1.126）。
2. 顶部 **高级 → 扩展管理器 → 导入**，选 `dist/cubebridge-minsys_v0.1.2.eext`。
3. 切到 **已安装**，确认 `CubeBridge · CubeMX 转最小系统` 状态为已启用。
4. 进扩展详情 → **配置**，勾上 **允许外部交互**（新装扩展默认禁用，这条必须勾，否则读不到 `.ioc`）。
5. 打开任意工程，双击一张**空白原理图页**。
6. 顶部 **高级 → CubeBridge → 从 .ioc 生成最小系统…**，选一份 CubeMX 存出来的 `.ioc`。
7. 等十几秒，画布长出器件和网络，弹出对账结果框。

装完、配权的机器只需第 5～7 步。想让入口出现在顶栏而不是"高级"里，在配置页再勾 **显示在顶部菜单**。

## 你要准备什么（CubeMX 端）

不需要"导出"任何中间文件——`.ioc` 就是 CubeMX 的工程文件，Ctrl+S 直接存盘。扩展直接读它。

1. 新建工程，型号选 **STM32F103C8Tx**，封装 **LQFP48**。型号或封装不对，扩展会直接报错停下。
2. 在 Pinout 里配置引脚。想让某个 GPIO 出网络名，就给它起 User Label（例如 PA5 设 GPIO_Output、Label 写 `LED_RUN`）；没起名的普通 GPIO 不引出，避免满屏 `$1N..`。配了 I2C/SPI/UART 的话按信号名引出（如 `USART1_TX`）。
3. Ctrl+S 保存，记住文件路径。Project Manager 里选工具链、Generate Code 那些都不用做，扩展一个字都不读。

扩展从 `.ioc` 里读 `File.Version`、`Mcu.Name`、`Mcu.Package`、`Mcu.PinN`、`<脚>.Signal`、`<脚>.GPIO_Label`。电源、地、复位、BOOT0、晶振、SWD 这 13 条固定网络是扩展内置的最小系统模板，不管 `.ioc` 配没配都会画。

## 从源码重新构建（任何机器）

要求 Node.js ≥ 20.17.0。扩展工程在 `extension/`，已经把官方 SDK 的多语言文档、演示页、git 副本等杂物清掉，只留构建必需文件。

```bash
cd extension
npm ci                  # 用 package-lock.json 精确装依赖，无需全局安装任何东西
npm run build           # 编译并打包 → build/dist/cubebridge-minsys_v0.1.2.eext
```

`npm ci` 在全新目录（没有 node_modules）下验证通过；构建脚本自建输出目录，不依赖预先存在的空目录。ZIP 条目时间已固定，**不同机器、不同时间构建出的 `.eext` 字节完全一致**，SHA256 为 `806c9e45cde8d3ec592ff596d8ab93505630a9c1214b415be839731b070afacb`。这一条是可复制传播的关键——别人构建出来的和你发布的是同一个包。

定版本改 `extension/extension.json` 的 `version`；改菜单改 `headerMenus.sch`；业务逻辑全在 `extension/src/index.ts`。

## 包里有什么

`dist/cubebridge-minsys_v0.1.2.eext`（36 KB）解压后只有四样：`.edaignore`、`extension.json`、`dist/index.js`、`images/logo.png`。没有 SDK 文档、没有 iframe 演示页、没有 Python。

生成内容：8 个器件（F103C8T6 + 两只 10k + 两只 100nF + 8MHz 晶振 + 两只 22pF）+ 13 条固定网络 + `.ioc` 里有名字的额外信号。器件按立创 C 号定位，名字对不上就报错，防止库更新后换料。生成完自动 DRC、导 PADS 网表逐网络核对脚数，结果写进完成对话框。样例 `samples/s1_minimal.ioc` 的结果：9 个网络全对，DRC 13 条全是 warning、无 error。

## 边界（说清楚）

只认 STM32F103C8T6 / LQFP48，只生成最小系统。`.ioc` 里配了 I2C/SPI/UART 目前只引网络名，不上拉、不画接口电路。不生成复位按键、BOOT0 跳线、SWD 排针。只画进当前活动图页，不新建工程、不切 A3。PCB 侧不参与。

扩展跑在 EDA 的 WebView 里，只能调 `eda.*`，**没有 Node、不能启动外部进程**，所以它没法反向调用 CubeMX；CubeMX 也没留第三方调用入口。两边靠纯文本 `.ioc` 联通，这是最合适也最可移植的接口。

器件库搜索 `lib_Device.search` 需要 EDA **联网**；半离线状态下会返回 undefined（扩展已兼容两种返回结构并给中文提示，但放不了器件）。装扩展、联网、开权限三件事齐了才能完整出图。

## 文档

- `docs/CubeBridge扩展-安装与使用.md` — 安装、使用、接口、边界的完整说明
- `docs/CubeBridge扩展-在嘉立创里的工作流程.html` — 7 步界面实拍 + 每步调用的 EDA 接口
- `docs/CubeMX设置优化提示-示例.html` — 从一份真实 `.ioc` 推导出 CubeMX 配置优化建议的示例
- `docs/CubeBridge-端到端实测报告.md` — CubeMX 真实生成 `.ioc` 到 EDA 的联调记录
- `docs/嘉立创EDA-使用说明.html` — 在 EDA 里读图、查 DRC、导网表、转 PCB、出 BOM

## 目录

```
extension/     交付源码：干净的官方 SDK 工程，npm ci && npm run build 出 .eext
dist/          发布包：cubebridge-minsys_v0.1.2.eext
samples/       CubeMX 样例 .ioc（s1 最小系统 / s2 UART+I2C / s3 SPI+按键）
data/          引脚映射表与器件 C 号注册表
cubebridge/    开发期 Python 命令行生成器（外部调用通道，批处理与回归测试用，不属于交付物）
tools/         开发期脚本：导出图片、造坏用例、GUI 自动化探针（不属于交付物）
tests/         46 个 Python 用例，回归解析与映射逻辑
docs/          说明、实拍与实测记录
```

`cubebridge/` 和 `tools/` 是开发期的批处理和验证工具，不参与交付；交付物只有 `extension/` 和 `dist/`。

## 退出码（Python 命令行部分）

0 通过，1 有 error 级问题或网表对不上，2 参数或文件错误。

```bash
python -m cubebridge parse samples/s3_spi_key.ioc
python -m cubebridge check samples/s3_spi_key.ioc --json
python -m cubebridge minimal
python -m unittest discover -s tests -t .
```
