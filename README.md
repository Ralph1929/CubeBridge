# CubeBridge

把 STM32CubeMX 的 `.ioc` 当唯一事实源，自动在嘉立创EDA生成可打样的原理图，并用网表与 `main.h` 反向校验引脚。

第一版只做 STM32F103C8T6 / LQFP48，只做原理图，不做 PCB 布线，不做反向同步。

## 当前进度

工作包 0（环境与可行性验证）**已通过**。2026-12-09 18:22 把专业版 4.1.126 装到 `D:\lceda-pro`（版本信息读自 exe 的 FileVersion），七连试探全部跑通：建工程、搜 C 号、放符号、连线、跑 ERC、导网表。实测明细与踩到的坑写在 `docs/cli-notes.md` 第八、九节。

已完成并自测通过：工作包 1（解析层）、工作包 2（映射层）、工作包 3 的一半（最小系统生成 + 网表对账）。

未开始：复位按键电路、五外设模板（UART/I2C/SPI/按键/LED）、三验闭环的另两验（BOM 与 `main.h` 反查）、真实 `.ioc` 端到端联调。

## 两种用法：EDA 扩展（推荐）/ 命令行

**扩展（在嘉立创里点菜单用）**：`ext/cubebridge/build/dist/cubebridge-minsys_v0.1.2.eext`，装法：高级 → 扩展管理器 → 导入；用法：高级 → CubeBridge → 从 .ioc 生成最小系统…，全程不离开 EDA。说明见 `docs/CubeBridge扩展-安装与使用.md`，实拍图在 `docs/eda/ext/`。

**命令行（批处理/回归测试用）**：下面这套 Python 命令，走 EDA 的外部调用通道。

## 用法

```bash
python -m cubebridge parse samples/s3_spi_key.ioc          # 看引脚契约表
python -m cubebridge check samples/s3_spi_key.ioc          # 契约 + 映射三重断言
python -m cubebridge check samples/s3_spi_key.ioc --json    # 机器可读输出
python -m cubebridge minimal                                # 生成最小系统，跑 ERC 与网表对账
python tools/export_schematic.py --project "<工程>.eprj3" --out out/render   # 导出 PNG 看效果
python -m unittest discover -s tests -t .                   # 跑测试
```

`minimal` 会自己起一个无窗口的 EDA 会话，生成完把服务关掉，不留窗口。要指定工程名用 `--name`，要指定 EDA 路径用 `--eda`。

`export_schematic.py` 用来"看图"：挂载磁盘上现成的 `.eprj3`，导出 PNG（默认 3000×2120）或 SVG（`--type SVG`）。PNG 宽度别超过 3000，再大渲染会慢到超时。

## 在嘉立创EDA里怎么看、怎么用

图文步骤（打开工程、读图、检查DRC、导出网表、转PCB、出BOM）在 `docs/嘉立创EDA-使用说明.html`，配的截图是软件实拍，存在 `docs/eda/`。当前可用的工程是 `C:\Users\Lenovo\Documents\LCEDA-Pro\projects\CubeBridge 最小系统-v8\CubeBridge 最小系统-v8.eprj3`，导出图在 `docs/render/minimal-system-v8.png`。

想驱动界面或取图，`tools/cdp.js` 走 `--remote-debugging-port=9222` 的 CDP 通道直接操作渲染进程（`node tools/cdp.js shot/eval/clk/dbl/wheel` 五个动作），`tools/ui_click.ps1` 是窗口级截图与点击的备用手段。

退出码：0 通过，1 有 error 级问题或网表对不上，2 参数或文件错误。

## 版面坐标约束（踩过才知道）

器件坐标不是随便给的，三条硬事实：

1. **A4 图框是 `(0,0)` 到 `(1170,825)`**，画布原点在左上，超出这个范围的器件直接画在图框外。第一版用负坐标，外围件全跑到框外，MCU 被边框压着。
2. **y 轴向上为正**，y 值越大在图上越靠上。把晶振当"靠下"放到 `y=170`，实际落在右下角标题栏里。
3. **标题栏占视觉右下角，约 `x>430 且 y<330`**，右侧那列器件的 y 必须抬到 350 以上才不压栏。

## 目录

```
cubebridge/     contract 契约表 / ioc_parser 解析层 / pinmap 映射层
                eda_cli 命令行桥 / builder 生成器 / __main__ 命令行
data/           pinmap 映射表（symbol_pin 已按实测改成 verified）+ parts 器件 C 号注册表
samples/        三份手写 .ioc 样例（不是 CubeMX 导出物，拿到真实文件后必须复验）
tests/          46 个用例：正常样例 + 坏 .ioc + 坏契约 + 坏映射表 + 符号核对 + 生成器守卫
docs/           cli-notes 实测记录 / testing-report 回归测试报告 / render 生成图（PNG + SVG）
out/            生成结果留档（最小系统的 .esch2 与网表对账说明）
tools/          export_schematic 导出图片 / make_negative_cases 派生坏用例 / probe 七连试探 JS 探针
```

## 四条硬规矩

1. 解析器不猜：`File.Version` 不是 6 直接拒绝；`Mcu.PinNb` 与实际条目数不符按截断处理报错。CubeMX 版本走白名单，白名单外只告警。
2. 映射不糊：脚名查不到、脚号重复、信号不在该脚复用表里，一律 error 并中止，不产出"看起来像对的"结果。
3. 符号要对：拿到真实符号后，脚号必须与映射表逐条相等，脚名允许带功能后缀（`PC13-TAMPER-RTC` 视作 `PC13`），对不上就报，不将就。
4. 走线不赌：不画长线，靠网络端口连接。实测导线在同高度横穿另一列引脚会自动生成连接点，长线极易误连。

## 生成结果长什么样

`python -m cubebridge minimal` 生成的一页原理图：一颗 STM32F103C8T6 加两只 10k、两只 100nF、一只 8MHz 晶振、两只 22pF。电源与地走电源/地标识，NRST、BOOT0、OSC、SWD 走网络端口。生成后自动导 PADS 网表，逐个网络比对脚数，八个网络全对才算通过。

实际成品图见 `docs/render/minimal-system-v4.png`（3000×2120 位图）与同名 `.svg`（矢量，可放大看引脚）。A4 图框固定，内容只占中间一块，四周留白是图幅决定的，不是没生成东西。
