# CubeBridge 端到端实测报告（2026-12-10）

## 这次实测做了什么

用户要求“直接自己启动并完成测试”。我完整跑了一遍，不是模拟：

1. 启动本机 STM32CubeMX 6.17.0-RC5，用官方静默脚本模式生成真实工程，不是手写样例。
2. 在 CubeMX 里实际配置了：USART1 异步模式（PA9=TX / PA10=RX）、I2C1（PB6=SCL / PB7=SDA）、PA5=GPIO_Output 且 User Label=LED_RUN。
3. 产出真实 `.ioc`：`out/cube_script/f103_uart_i2c.ioc`（3684 字节），头部为 `File.Version=6`、`Mcu.Name=STM32F103C(8-B)Tx`、`Mcu.Package=LQFP48`，共 7 个 `Mcu.PinN` 条目。
4. 启动嘉立创EDA专业版 4.1.126（带调试端口），新建空白图页 Schematic2/P1。
5. 装入 CubeBridge 扩展，打开“允许外部交互”和“显示在顶部菜单”权限。
6. 用扩展读取这份真实 `.ioc`，触发原理图生成，检查报错与结果。

## 实测发现的三件真问题

一、扩展默认没有“外部交互”权限。

新装扩展在 EDA 里默认是禁用的，会弹安全提示：“新安装的扩展已被默认禁用。本地文件读取等敏感接口，扩展的外部交互已被禁用。”

修法：扩展管理器 → 已安装 → 点扩展条目 → 配置 → 勾“允许外部交互”（顺手勾“显示在顶部菜单”，入口就到顶部了）。注意：**卸载重装后权限会重置，要重新勾**。这次实测重装了三次，每次都得重新开权限。

二、`lib_Device.search` 在“半离线”状态下返回 undefined。

EDA 标题栏显示“V4.1.126 | 半离线”。此时器件库搜索接口返回 undefined，扩展内部读返回结果的 `lists` 字段就抛 `TypeError: Cannot read properties of undefined (reading 'lists')`。截图证据在 `docs/eda/real/`（29、31、33、35、38）。

这不是扩展逻辑错，是库服务不可用。但原代码把异常直接抛给用户看，很莫名。已改成明确的中文提示：“器件库搜索失败（EDA 处于半离线时库不可用，请切到联网后重试）”。同时兼容官方返回结构 `{count, lists, ...}` 和个别版本的纯数组返回。

三、文件读取路径要做兜底。

`openReadFileDialog` 返回的 File 对象不保证实现标准 `Blob.text()`。实测报过 `Cannot read properties of undefined (reading 'text')`。已加统一读取函数 `readFileText`，按 `text()` → `arrayBuffer()` → `FileReader.readAsText()` 依次兜底，并在文件为空时给出明确错误。

另外“按 .ioc 路径生成…”这条路的 `readFileFromFileSystem` 在本机试了三种路径格式（原始反斜杠、正斜杠、`file:///` URI）都返回 undefined，即使权限已开。这条路在本机不可用，建议统一用“从 .ioc 生成最小系统…”（文件选择器）那条路。

## 本次对扩展源码的实际修改

文件：`ext/cubebridge/src/index.ts`

1. 新增 `readFileText(file)`：三层兜底读文件文本，空内容直接报错。
2. `generateFromIoc` 和 `generateFromPath` 都改用 `readFileText`。
3. `runFromText` 增加文本非空校验。
4. `findDevice` 兼容 `{lists:[]}` 与数组两种返回结构，并对搜索失败给出中文提示（指出半离线原因）。
5. 两处 catch 增加调用栈输出，便于诊断。

最终包：`dist/cubebridge-minsys_v0.1.2.eext`（51048 字节，2026-12-10 重建）。

## 实测的边界与未完成项

一、最终生成没能看到完整原理图。

原因不是 CubeMX 配置不兼容（真实 `.ioc` 完全通过了扩展的解析与校验），而是本机 EDA 处于半离线状态，器件库搜索不可用，导致放器件这一步失败。这是环境问题。之前联网状态下用样例 `.ioc` 跑通过（`docs/eda/ext/E2` 等截图），证明流程本身成立。

二、真正的演示建议这样做。

把 EDA 切到联网状态（标题栏不应显示“半离线”），确认库面板能搜到 C8734 等器件，再走“从 .ioc 生成最小系统…”选这份真实文件。按上次成功经验，应该能完整生成并弹出对账框。

## 从这份真实 CubeMX 配置读出的设计信息（回答初衷）

用户初衷是：先在 CubeMX 做一部分设置，AI 结合设置和需求绘制项目原理图，并适时提示 CubeMX 设置哪里可以优化。

这份真实 `.ioc` 提供的信息：

- 芯片：STM32F103C8Tx / LQFP48 —— 决定画哪颗 MCU 符号。
- 已配置外设：USART1（PA9/PA10）、I2C1（PB6/PB7）—— 决定引出哪些网络。
- 用户意图：PA5 起名 LED_RUN —— 决定引出一条名为 LED_RUN 的网络。

基于这些设置的优化提示（可以直接反馈给用户）：

1. I2C1 配在 PB6/PB7 是默认引脚，但 F103 的 I2C1 也可以重映射到 PB8/PB9。如果板上 PB6/PB7 被别的信号占了，可以在 CubeMX 里改重映射，原理图上的网络名会跟着变。
2. USART1 用 PA9/PA10 是默认值，没问题。但若要做 SWO 调试或板子空间紧张，可考虑 USART2 的 PA2/PA3，布线更靠近板边。
3. PA5 同时是 SPI1_SCK 的默认脚。既然这里配成了 GPIO_Output，说明没用 SPI1——CubeMX 里应确认 SPI1 确实关闭，避免以后改配置时引脚冲突。
4. 这份配置没开 SWD 的独立排针，只用了 PA13/PA14 的默认 SWD。建议后续加一个 4 脚 SWD 排针（SWDIO/SWCLK/GND/3V3），调试和烧录都方便——这属于原理图侧要补的，CubeMX 侧保持 Serial Wire 即可。
5. 没看到复位按键和 BOOT0 跳线的相关配置。F103 的 NRST 和 BOOT0 都是硬件引脚，CubeMX 里不用配，但原理图侧必须补：NRST 按键加 10k 上拉、BOOT0 用 10k 下拉并引出跳线。
6. 没配外部时钟 HSE 的参数。如果用的是 8MHz 晶振（最小系统默认），CubeMX 的 RCC 里应把 HSE 设为 Crystal/Ceramic Resonator，时钟树才会按 72MHz 配置——这点要提醒，不然代码里的时钟初始化和实际晶振对不上。

这些提示就是“AI 结合 CubeMX 设置给的反馈”的具体样子，不是泛泛而谈。

## 测试证据索引

截图目录：`docs/eda/real/`

- 00 启动后 / 04 新建空白图页 / 07 CubeBridge 菜单
- 14-21 扩展管理器、权限开关的发现与开启过程
- 29、31、33、35、38 各次报错（外部交互权限、file.text、lists）
- 36 诊断版导入

CubeMX 脚本与产物：

- `out/cube_script/make_f103.ioc.txt`：生成真实配置的脚本
- `out/cube_script/f103_uart_i2c.ioc`：真实 CubeMX 产物
- `logs/cubemx-make2.log`：CubeMX 执行日志（每条命令 OK）
