# CLI 能力实测记录（工作包 0 出口产物）

探测时间：2026-12-09 17:50–18:05（本机 Windows，当前会话）
探测方式：文件系统扫描、可执行文件版本信息读取、jar 清单读取。未安装软件、未卸载软件、未启动任何 GUI 程序、未改动系统设置。
结论先行：**Go/No-Go = 通过**。2026-12-09 18:22 专业版 4.1.126 装好后七连试探全部跑通，详见第八节；本节第一至五章保留的是升级前的旧状态，不要按它下判断。

## 一、本机实际环境（实测事实）

1. 嘉立创EDA专业版：已安装，路径 `C:\Program Files\lceda-pro\lceda-pro.exe`，版本 **2.2.42.2**（读自安装目录的 `version` 文件）。这正是方案第十一章点名要升级掉的那个版本，没有 CLI。
2. 嘉立创EDA标准版：已安装，路径 `C:\Program Files\lceda\lceda.exe`，版本 6.5.51。标准版无 CLI，且不在方案范围（方案只走专业版）。
3. STM32CubeMX：已安装，路径 `F:\STM32CubeMX\STM32CubeMX.exe`，版本 **6.17.0-RC5**（读自 exe 的 FileVersion）。与方案假设 A3 固定的 6.12 **冲突**。
4. Python 3.13.14、Git 2.55.0.windows.3 可用，符合方案要求。
5. `D:\CubeBridge` 已建，目录骨架（cubebridge / templates / data / samples / tests / docs）已就位，仓库已 init 并完成首次提交。
6. `.ioc` 样例：用户目录、桌面、F 盘 CubeMX 目录范围内搜索，0 个结果。手上没有任何真实 `.ioc`。
7. 当前会话非管理员：查注册表被安全策略直接拦（`reg.exe` 在黑名单），与历史日志 2026-11-13 "非管理员、无法 UAC" 的判断一致。

## 二、七连试探逐条状态

1. 建工程 — 无法试探。专业版 2.2.42.2 没有 CLI，命令行入口不存在。
2. 搜器件（F103C8T6 的 C 号）— 无法试探。同上，且商城接口未接入。
3. 放符号 — 无法试探。同上。
4. 连一根线 — 无法试探。同上。
5. 跑 ERC — 无法试探。同上。
6. 导网表 — 无法试探。同上。
7. `lceda-pro doctor` — 命令不存在。属"软件版本不支持"，不是命令写错。

五件必备（建工程、搜器件、放符号、连线、ERC、导网表）通过 **0 / 5**（连线与放符号合并计一件）。按方案第 1 周判据，属"跑不通"，应转第十章降级方案；但降级方案里的"人工导入"同样依赖 4.x 专业版，当前也验证不了。

## 三、阻塞项

B1 专业版版本过老（2.2.42.2 < 4.1.70），无 CLI。升级要卸载重装，需管理员权限；当前会话拿不到 UAC，这一步必须由人手动完成，或者换有管理员权限的会话。B2 CubeMX 是 6.17.0-RC5，不是方案 A3 锁定的 6.12。按方案写死 6.12 检查，解析器会直接拒绝本机导出的任何 `.ioc`。这是方案与现实的直接冲突，必须先拍板改哪一头。
B3 没有任何真实 `.ioc` 文件。工作包 1 的出口判据（三份样例核对）目前无法满足。
B4 安装包下载通道存疑。历史日志记录本机 curl / Invoke-WebRequest 走 HTTPS 报 schannel `SEC_E_NO_CREDENTIALS`，GitHub Release 大文件也失败过。所以"我去下个 EDA 4.x 安装包"这条路成功率不高，别抱期望。
B5 立创符号的脚号口径未定。方案原话是"`PA5` ↔ 立创符号 5 号脚"，但立创符号引脚编号可能是封装脚号（PA5 = 第 15 脚），也可能是符号内部顺序号。口径不同，映射表结构不同，断言也要重写。

## 四、影响判断

工作包 1、2 技术上不依赖 EDA，但出口判据都要求"用真实 `.ioc` 核对通过"和"符号脚号存在性断言通过"。B2、B3、B5 不解决就动工，写出来的是无法验证的代码，属于自欺。所以先停在工作包 0 的门口，等 B1–B5 有结论。

## 五、待确认（拍板后才能继续）

Q1 专业版 4.1.70+ 谁来装。
Q2 CubeMX 版本口径：沿用本机 6.17 并放宽方案 A3，还是另装 6.12 严格锁版本。
Q3 脚号口径：映射表按封装脚号建（PA5 = 15）并另留符号脚号字段，还是直接假定两者一致。

## 六、自查与修正

本轮第一遍探测把"EDA 未安装 / CubeMX 未安装"写进了记录，是错的。原因是搜索用了 `ls /c/Program\ Files*/LCEDA*` 这种大小写敏感的通配，实际目录名是小写 `lceda-pro`，被漏掉；`STM32CubeMX` 也不在 Program Files 而在 F 盘。正确做法是用 `find -iname` 做不区分大小写的深搜，并解析桌面快捷方式的目标路径。这条已作为方法教训保留在本文，不重复犯。

## 七、安装尝试记录（2026-12-09 18:00–18:30）

1. 下载通道：curl 现在能走 HTTPS，旧日志里那条 schannel `SEC_E_NO_CREDENTIALS` 已经过期，按规则重探一次即成功。真实直链是 `https://image.lceda.cn/files/lceda-pro-windows-x64-4.1.126.exe`。页面上的 `data-url` 只是 `/files/...` 相对路径，套到 lceda.cn 会 302 到 oshwhub.com 然后 404；官方接口 `/api/files/download-url` 要求登录才给真链，未登录返回 422。安装包 238,076,248 字节，分两段下完，落盘字节与服务器 Content-Length 完全一致。
2. 安装：安装包是 Inno Setup 打包。以 `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=D://lceda-pro /LOG=...` 静默安装，**退出码 1，日志文件根本没生成**。这与历史日志里 Thonny 那次现象完全一致：非管理员会话（本会话 IsAdmin=False）里 Inno 安装器申请提权失败，直接静默退出。提权这一步在会话内绕不过去，也不再重试同类命令。
3. 已备一键脚本：`D://CubeBridge//tools//install-lceda-pro.bat`，桌面有副本 `install-lceda-pro.bat`。双击 → Windows 弹 UAC → 点"是" → 静默装到 `D://lceda-pro`，结果写 `D://installers//install-result.txt`（成功写 success，失败写 failed 并带退出码）。脚本是纯 ASCII + CRLF，避免 cmd 解析中文乱码。
4. 装完立刻可跑：`python tools/probe_cli.py`，依次探测 `--version` / `--help` / `doctor` / `--cli doctor` / `cli --help` 五条，每条 20 秒超时，结果落 `docs/cli-probe.json`，带退出码与输出前 2000 字。`--dry-run` 只打印命令不启动进程。
5. 还没做的：CubeMX 虽然装好了，但导 `.ioc` 需要 GUI 交互，本轮没有启动它的图形界面（避免留下无人处理的窗口）。等 EDA 装好后一并处理。

## 八、七连试探实测（2026-12-09 18:22 起，4.1.126 装好之后）

专业版已装到 `D://lceda-pro`，VersionInfo 读出来 FileVersion 与 ProductVersion 都是 **4.1.126**，`version` 文件里是 `v41.2.1-jlc-sa-win-x64.6`（两处口径不同，以 exe 版本信息为准）。安装脚本写回的 `install-result.txt` 是 `success installer_exit=0`，这次是真的装成了。

命令行入口确认：`D://lceda-pro//lceda-pro.exe <命令>`。`--help` 能列出 activate / open / stop / doctor / session / mode / invoke / functions / doc / format 十组命令，还能 `--mcp http --port 3030` 起 MCP 服务。`doctor` 返回 `{"endpoint":"JLCEDAPro56135276","connected":false,...}`，说明端点在本机起着，但没连云端，运行模式实测是 `HALF_OFFLINE`（半离线）。

七件事逐条实测结果如下，全部为真跑，命令与返回都在 `tools/probe/` 下的探针文件里可复现。

1. 建工程｜通过｜`eda.dmt_Project.createProject(名称, 工程名, undefined, undefined, 描述, undefined, "eprj3")` 返回工程 UUID。两个坑：`fileFormat` 必须传小写 `"eprj3"`，传大写 `"EPRJ3"` 会被忽略、静默落成单文件 `.eprj2`；`eda.EDMT_ProjectFileFormat` 这个枚举对象在 invoke 环境里不存在，别指望拿枚举成员。eprj3 工程落在 `C://Users//Lenovo//Documents//LCEDA-Pro//projects//<工程名>//`，里面是一个 `.eprj3` 索引文件加一份 `eprj3-intro.md`，是文本目录，可以进 git。

2. 建原理图｜通过，但有前置条件｜裸会话（没打开工程的 session）里直接调 `createSchematic` 返回空，必须先用 `eda.dmt_Project.openProject(uuid)` 把目标工程切成当前工程，再 `waitForReady(uuid, 60000)`，之后建图才给 UUID。顺序错了不会报错，只返回 undefined，很容易误判成接口不可用。

3. 搜器件（C 号）｜通过｜`eda.lib_Device.search(关键字, ...)` 离线可用（本地库存），返回项的 `supplierId` 就是立创编号。实测搜 `STM32F103C8T6` 得 9 条，第一条 `supplierId = C8734`，封装 `LQFP-48_L7.0-W7.0-P0.50-LS9.0-BL`，符号 UUID 与封装 UUID 都给了。搜 `C25804` 直接命中 10k 0603 电阻。

4. 放符号｜通过｜`eda.sch_PrimitiveComponent.create(搜索项, x, y)` 返回图元对象，`primitiveId` 形如 `e86256545235d2f9`。坐标是**绝对坐标**，不是相对器件锚点的偏移。

5. 取引脚｜通过，但对象是惰性的｜`eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(pid)` 返回 48 个引脚，每个引脚对象的字段带 `async: true`，`pinName` / `pinNumber` / `x` / `y` 必须逐个 `await` 才拿得到真实值；直接比较 `p.pinName === "PA5"` 永远不成立。另外传 pid 时也要传**已 await 的值**，传 Promise 会返回 0 个引脚。

6. 连一根线｜通过｜`eda.sch_PrimitiveWire.create(段数组, 网络名)`。三个硬结论：一是 `line` 必须传**段数组** `[[x1,y1,x2,y2],[x2,y2,x3,y3]]`，传扁平 `[x1,y1,x2,y2,x3,y3]` 会报 `create failed!`；二是每段只能水平或垂直，斜线一律失败；三是引脚对象给的 `x,y` 就是可连接端点，实测从 PA5 的 `(-85,-25)` 起笔直接连上，不需要按 `pinLength` 再往外偏。传第二个参数可直接命名网络，实测 `PROBE_NET` 出现在网表里。

7. 跑 ERC｜通过｜`eda.sch_Drc.check(true, false, true)` 返回违规数组，元素带 `type`（`warn` / `error` / `fatalError`）。`strict=true` 时 warn 也算不通过，所以"零 error 但返回 false"是正常行为。调用前先 `eda.sch_Document.waitForAllDocsConsistent()`，否则读到的是画布重建前的旧结果。

8. 导网表｜通过，但要选对类型｜`eda.sch_Netlist.getNetlist(type)` 的 `ESYS_NetlistType` 有 Allegro / PADS / Protel2 / JLCEDA / EasyEDA / DISA 等。**只有 PADS 和 Allegro 带连接关系**，实测 PADS 输出 `*SIGNAL* PROBE_NET U1.15 R1.2`，能直接判定引脚归哪个网络；JLCEDA 与 EasyEDA 那份 JSON 只有 components、没有 nets，顶层键是 version / projectId / components / designRule 之类，拿它验连通性会永远查到 0 个网络。这一点如果搞错，会把"连线成功"误判成"连线失败"。

## 九、由实测修正的方案认知

1. 脚号口径确认：**立创符号的引脚编号就是封装脚号**。实测 STM32F103C8T6 符号共 48 脚，PA5 的 `pinNumber` 是 `"15"`，与 LQFP48 数据手册一致。工作包 2 里 `symbol_pin` 字段标 `assumed` 的地方可以改 `verified`。
2. 引脚名带后缀：符号里 PC13 的 `pinName` 是 `PC13-TAMPER-RTC`，PC14 是 `PC14-OSC32_IN`。映射层按 `PA5` 这种纯名匹配会漏掉带后缀的脚，必须做"整名相同 或 取 `-` 前的部分相同"两段匹配。这是本次实测才暴露的问题，原方案没写。
3. 走线要避让：导线在 y 相同的位置横穿另一列引脚会**自动生成连接点**。第一次实验从 PA5 往右拉水平线，正好在 y=-25 穿过右列的 PA13，结果 PA13 与电阻连成一个网，PA5 反而落单。生成器必须保证走线路径不经过任何其它引脚坐标，不能只保证起点终点对。
4. 网络名可以直接指定：连线时第二个参数即网络名，不需要另外建网络标签。这对"`PA5` 就叫 `USART1_TX`"这类需求够用。
5. 建工程与建图都不需要 GUI：全程 `open --headless true` 起的无窗口会话就能做完，没有弹窗、没有留窗口。
