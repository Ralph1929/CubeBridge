# CubeBridge 扩展（嘉立创EDA专业版）

这是一个嘉立创EDA专业版的官方扩展，不是外挂脚本。装上以后在 EDA 菜单里点两下，就能把 STM32CubeMX 的 `.ioc` 变成一张 F103C8T6 最小系统原理图，全程在 EDA 里完成。

安装包在仓库的 `dist/cubebridge-minsys_v0.1.2.eext`，源码在 `extension/`（基于嘉立创官方 `easyeda-api-sdk`，`npm ci && npm run build` 出包）。这份文档在任何机器上都适用，不依赖某个特定路径。

## 装一次

1. 打开嘉立创EDA专业版，版本 3.2.0 及以上（本机验证版本 4.1.126）。离线也能装，但生成时要联网，原因见文末。
2. 顶部 **高级 → 扩展管理器**。
3. 点左下角 **导入**，选仓库里的 `cubebridge-minsys_v0.1.2.eext`。
4. 切到 **已安装**，看到 `CubeBridge · CubeMX 转最小系统`，状态 **已启用**。
5. 点扩展条目进详情 → **配置**页，勾上 **允许外部交互**。新装扩展默认是禁用的，安全提示里说的"本地文件读取等敏感接口"就是这一项；不勾会读不到 `.ioc`。卸载重装会重置，重装后要重新勾。

想让入口出现在顶部菜单栏而不是藏在"高级"里，同一个配置页再勾 **显示在顶部菜单**。

## 用一次

1. 在 CubeMX 里新建 STM32F103C8Tx / LQFP48 工程，配好引脚、给想引出的 GPIO 起 User Label，Ctrl+S 保存成 `.ioc`。不用 Generate Code，不用选工具链。
2. 在 EDA 里打开任意工程，双击一张**空白原理图页**（不要用已有内容的页，会叠加）。
3. 顶部 **高级 → CubeBridge → 从 .ioc 生成最小系统…**（勾了顶部菜单就直接点顶栏 CubeBridge）。
4. 文件选择器里选那份 `.ioc`。
5. 等十几秒，画布长出器件和网络，弹"CubeBridge 生成完成"框，里面是对账结果。

如果文件选择器不方便，用 **高级 → CubeBridge → 按 .ioc 路径生成…**，把绝对路径粘进去。这条路依赖"允许外部交互"权限；本机实测这条路的 `readFileFromFileSystem` 对反斜杠、正斜杠、`file:///` 三种路径格式都返回 undefined，建议统一用上面的文件选择器那条路。

## 它在 EDA 里做了什么

扩展跑在 EDA 进程内，调的是官方 `eda.*` 接口，没有外部程序参与。

| 步骤 | 用到的接口 |
| --- | --- |
| 选文件、读文本 | `sys_FileSystem.openReadFileDialog` / `File.text()`（带 text→arrayBuffer→FileReader 三层兜底） |
| 解析并校验 .ioc | 纯 JS（版本、型号、封装、引脚计数） |
| 放器件 | `lib_Device.search` + `sch_PrimitiveComponent.create` |
| 挂网络 | `sch_PrimitiveWire.create` + `createNetPort` / `createNetFlag` |
| 自检 | `sch_Drc.check` + `sch_Netlist.getNetlist("PADS")` |

校验规则：`File.Version=6`、`Mcu.Name` 是 STM32F103C8（`STM32F103C(8-B)Tx` 这种写法也认）、`Mcu.Package=LQFP48`、`Mcu.PinNb` 和实际 `Mcu.PinN` 条数一致。任何一条不符就直接报错并说明是哪一条，不会生成半张图。

生成内容：8 个器件（STM32F103C8T6 C8734、2 只 10k C25804、2 只 100nF C14663、8MHz 晶振 C12674、2 只 22pF C140958），13 条固定网络（3V3、GND、NRST、BOOT0、OSC_IN/OUT、SWDIO/SWCLK），加 `.ioc` 里配过且起了名字的额外信号。器件名对不上就报错，防止库更新后换料。

生成完自动跑 DRC、导 PADS 网表逐网络核对脚数。样例 `samples/s1_minimal.ioc` 结果：9 个网络全对，DRC 13 条全是 warning（格点 + 单网络），没有 error。

## 现在还不支持的

只认 STM32F103C8T6 / LQFP48，换型号要改 `extension/src/index.ts` 的 `PARTS` 和引脚表。只生成最小系统，`.ioc` 里配了 I2C/SPI/UART 这类外设目前只把信号引脚引成网络名，不摆上拉、不画接口电路。不生成复位按键、BOOT0 跳线、SWD 排针。生成到当前活动图页，不新建工程、不切 A3。网络名文字挨得较紧（A4 图幅限制），放大 200% 以上能看到个别标签贴得近，但没有压字。

器件库搜索 `lib_Device.search` 需要 EDA 联网。半离线状态下这个 API 返回 undefined，扩展已兼容 `{lists:[]}` 与数组两种返回结构、并给中文提示，但放器件那步做不了。装扩展、联网、开权限三件事齐了才能完整出图。

## 从源码构建（给别人用）

要 Node.js ≥ 20.17.0。源码工程在 `extension/`，已从官方 SDK 里清掉多语言文档、演示 iframe 和 git 副本，只留构建必需文件。

```bash
cd extension
npm ci                  # 用 package-lock.json 精确安装，无需全局装任何东西
npm run build           # → build/dist/cubebridge-minsys_v0.1.2.eext
```

打包脚本自建输出目录，不依赖预先存在的空目录。ZIP 条目时间固定，不同机器、不同时间构建出的 `.eext` 字节完全一致，SHA256 为 `806c9e45cde8d3ec592ff596d8ab93505630a9c1214b415be839731b070afacb`。改版本号在 `extension.json` 的 `version`，改菜单在 `headerMenus.sch`，业务逻辑全在 `src/index.ts`。

## 和开发期 Python 命令行的关系

仓库里的 `cubebridge/` Python 生成器走 EDA 的外部调用通道（`lceda-pro.exe invoke` 跑一段 JS），适合批处理和自动化测试，不参与交付。扩展是把同一套逻辑搬进 EDA 内部，给的是"在软件里点几下就行"的用法。两边读同一份 `data/parts_f103c8t6.json` 的实测型号，生成的图结构一致。
