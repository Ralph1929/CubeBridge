# CubeBridge 扩展（嘉立创EDA专业版）

这是一个 **嘉立创EDA专业版的扩展**，不是外挂脚本。装上以后在 EDA 的菜单里点两下，就能把 STM32CubeMX 的 `.ioc` 变成一张 F103C8T6 最小系统原理图，全程在 EDA 里完成。

扩展包：`D:\CubeBridge\ext\cubebridge\build\dist\cubebridge-minsys_v0.1.2.eext`
源码：`D:\CubeBridge\ext\cubebridge\src\index.ts`（构建基于官方 `easyeda-api-sdk`，`npm run build` 出包）

## 装一次

1. 打开嘉立创EDA专业版（本机 4.1.126，离线模式也能用）。
2. 顶部 **高级 → 扩展管理器**。
3. 点左下角 **导入**，选上面的 `.eext` 文件。
4. 切到 **已安装** 标签，能看到 `CubeBridge · CubeMX 转最小系统`，状态是 **已启用**。
   - 想让它出现在顶部菜单栏而不是“高级”里，可以在扩展详情里勾“显示在顶部菜单”。

## 用一次

1. 打开任意工程，双击一张**空白的原理图页**（不要用已经有内容的页，会叠加）。
2. 顶部 **高级 → CubeBridge → 从 .ioc 生成最小系统…**
3. 弹出文件选择器，选一份 CubeMX 的 `.ioc`。
4. 等十几秒，画布上就长出器件和网络；结束后弹一个“CubeBridge 生成完成”的框，里面是对账结果。

如果文件选择器不方便（比如要重复跑同一份），用 **高级 → CubeBridge → 按 .ioc 路径生成…**，直接把绝对路径粘进去。这条路要用到“本地文件读取”，第一次会弹一次安全提示，点确认即可。

## 它在 EDA 里到底做了什么

扩展跑在 EDA 进程内，调的是官方 `eda.*` 接口，没有外部程序参与：

| 步骤 | 用到的接口 |
| --- | --- |
| 选文件、读文本 | `sys_FileSystem.openReadFileDialog` / `File.text()` |
| 解析并校验 .ioc | 纯 JS（版本、型号、封装、引脚计数） |
| 放器件 | `lib_Device.search` + `sch_PrimitiveComponent.create` |
| 挂网络 | `sch_PrimitiveWire.create` + `createNetPort` / `createNetFlag` |
| 自检 | `sch_Drc.check` + `sch_Netlist.getNetlist("PADS")` |

校验规则：`File.Version=6`、`Mcu.Name` 是 STM32F103C8（`STM32F103C(8-B)Tx` 这种写法也认）、`Mcu.Package=LQFP48`、`Mcu.PinNb` 和实际 `Mcu.PinN` 条数一致。任何一条不符就直接报错并说明是哪一条，不会生成半张图。

生成内容：

- **8 个器件**：STM32F103C8T6（C8734）、2 只 10k（C25804）、2 只 100nF（C14663）、8MHz 晶振（C12674）、2 只 22pF（C140958）。器件名对不上就报错，防止库更新后换料。
- **13 个固定网络**：3V3 四个电源脚、GND 三个地脚、NRST、BOOT0、OSC_IN/OSC_OUT（接晶振和负载电容）、SWDIO/SWCLK。
- **额外信号**：`.ioc` 里配置过、又起了名字的引脚（例如 `PA5` 配成 GPIO 且标签写 `LED_RUN`，就引出一个 `LED_RUN` 网络端口）。没起名字的普通 GPIO 不引出来，避免满屏 `$1N..`。

生成完自动跑 DRC，再导 PADS 网表，把“我挂了多少个脚”和网表里每个网络的脚数逐个核对，结果直接写在完成对话框里。本次样例（`samples/s1_minimal.ioc`）的结果：9 个网络全部一致，DRC 13 条全是 warning（格点 + 单网络），没有 error。

## 现在还不支持的

- 只认 **STM32F103C8T6 / LQFP48**；换型号要往 `PARTS` 和引脚表里加。
- 只生成**最小系统**。`.ioc` 里配了 I2C/SPI/UART 这类外设时，目前只把对应信号引脚引成网络名，不会自动摆上拉电阻、不画接口电路。
- 不生成复位按键、BOOT0 跳线、SWD 排针。
- 生成到**当前活动图页**，不会新建工程；“重名工程”这套逻辑留在原来的 Python 命令行里。
- 网络名文字挨得比较紧（A4 图幅限制），放大 200% 以上能看到个别标签贴得近，但没有压字。

## 和原来那套 Python 命令行的关系

`cubebridge/` 里的 Python 生成器还在，它走的是 EDA 的**外部调用通道**（`lceda-pro.exe invoke` 跑一段 JS），适合批处理和自动化测试。扩展是把同一套生成逻辑搬进 EDA 内部，给的是“在软件里点几下就行”的用法。两边都读同一份 `data/parts_f103c8t6.json` 的实测型号，生成的图结构一致。

## 开发与打包

```
cd D:\CubeBridge\ext\cubebridge
npm install          # 第一次
npm run build        # 编译 + 打包 → build/dist/cubebridge-minsys_v<版本>.eext
```

改版本号在 `extension.json` 的 `version`；改菜单在 `headerMenus.sch`；业务逻辑全在 `src/index.ts`。
