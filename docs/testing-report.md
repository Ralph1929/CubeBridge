# CubeBridge 现有功能回归测试报告

- 时间：2026-12-09 19:00–19:25
- 对象：`D:\CubeBridge` 仓库当前 HEAD（工作包 0–3 产物）
- 环境：本机 `D:\lceda-pro\lceda-pro.exe` 4.1.126，运行模式 HALF_OFFLINE；Python 3.13.12
- 结论：**功能可用，36 项可执行检查全部符合预期；挖出并修掉 2 个真实缺陷**

## 一、测试范围

只测已经做出来的东西，没做出来的（五外设模板、BOM、`main.h` 反查、真实 `.ioc` 联调）不在本次范围。

| 层 | 被测对象 | 判据 |
|---|---|---|
| 单元 | `tests/` 全部用例 | 全过 |
| 解析层 | `cubebridge/ioc_parser.py` + `samples/` 三份正例 | 退出码 0，脚数与信号正确 |
| 映射层 | `cubebridge/pinmap.py` + `data/pinmap_f103c8t6_lqfp48.json` | 退出码 0，三重断言无 error |
| 异常拦截 | 6 份坏 `.ioc` + 3 份坏映射表 | 全部被拦，报错指到具体位置 |
| 生成层 | `cubebridge/builder.py` 端到端 | 生成成功，ERC 零 error，PADS 网表脚数对账全对 |

## 二、单元测试

```
python -m unittest discover -s tests -t .
Ran 46 tests in 0.101s
OK
```

46 个用例覆盖：五类坏 `.ioc`、三个坏契约、三份坏映射表、符号脚名带后缀的规范化、生成器参数校验。

## 三、正常路径

三份手写样例（**不是 CubeMX 导出物**，这点必须记得）逐份跑 `check`：

| 样例 | 绑定脚数 | 问题数 | 退出码 |
|---|---|---|---|
| `s1_minimal.ioc` | 6 | 0 | 0 |
| `s2_uart_i2c.ioc` | 8 | 0 | 0 |
| `s3_spi_key.ioc` | 10 | 0 | 0 |

抽 `s3` 的绑定结果核对脚号口径，与 LQFP48 数据手册逐个一致：

```
脚  2  PC13   GPIO_Output     14  PA4   SPI1_NSS      16  PA6  SPI1_MISO
脚  5  PD0    RCC_OSC_IN      15  PA5   SPI1_SCK      17  PA7  SPI1_MOSI
脚  6  PD1    RCC_OSC_OUT     18  PB0   GPIO_Input    34  PA13 SYS_JTMS-SWDIO
                                                       37  PA14 SYS_JTCK-SWCLK
```

`parse` 只解析不查映射，输出一行摘要；`check --json` 输出 `bindings` + `issues` 结构化结果，字段与 `contract.py` 的 dataclass 一一对应。

## 四、异常路径（这一层的价值所在）

六份坏 `.ioc`，每份只改一处：

| 用例 | 改动 | 实际报错 | 退出码 |
|---|---|---|---|
| `n1_version` | `File.Version=4` | `FILE_VERSION  File.Version=4 不在支持范围 6，拒绝解析` | 1 |
| `n2_truncated` | `Mcu.PinNb=20`（实际 11 条） | `COUNT_MISMATCH  Mcu.PinNb 声明 20 条，实际读到 11 条，文件可能被截断` | 1 |
| `n3_wrong_chip` | CPN 换 RCT6 + 封装换 LQFP64 | `CHIP_MISMATCH / MCU_UNSUPPORTED / PACKAGE_UNSUPPORTED`（3 条） | 1 |
| `n4_wrong_package` | `Mcu.Package=LQFP64` | `PACKAGE_UNSUPPORTED  LQFP64 不在支持范围 LQFP48` | 1 |
| `n5_ghost_pin` | `PB0` → `PA20` | `PIN_UNKNOWN  [PA20] PA20 在 LQFP48 映射表里不存在` | 1 |
| `n6_bad_signal` | `PA5.Signal=SPI2_SCK` | `SIGNAL_NOT_ON_PIN  [PA5] PA5 不支持 SPI2_SCK，可选：SPI1_SCK/ADC12_IN5` | 1 |

三份坏映射表，在**加载期**就被拒，退出码 2（与数据内容错误区分开）：

| 用例 | 改动 | 实际报错 |
|---|---|---|
| `pinmap_dup_pin` | PA5 脚号 15 → 16 | `脚号 16 被 PA5 和 PA6 同时占用` |
| `pinmap_out_of_range` | PA0 脚号 → 99 | `PA0 的 symbol_pin=99 超出 1–48` |
| `pinmap_bad_kind` | PA1 的 kind → `analog_ish` | `PA1 的 kind=analog_ish 不合法，应为 power/io/reset/boot` |

另测：传入不存在的 `.ioc`，报 `找不到 .ioc 文件`，退出码 2。

N6 那条报错里带“可选：SPI1_SCK/ADC12_IN5”，是映射表反查该脚复用能力得到的——不是写死的文案，改表即改提示。

## 五、生成层端到端

三次真实生成（每轮都起无窗口会话、跑完关服务）：

| 轮次 | 条件 | 结果 | 耗时 |
|---|---|---|---|
| 1 | 冷启动，工程名撞车 | `createProject 返回空` → 失败（**缺陷 D1**） | 6s |
| 2 | 换名 `CubeBridge 最小系统-回归` | 通过，8 器件 21 步 | 73s |
| 3 | 修复后，故意用重名 `CubeBridge 最小系统` | 通过，自动改名 `CubeBridge 最小系统 1796814825` | 65s |

第 3 轮的网表对账（PADS 类型，八网络脚数全对）：

```
3V3      7 脚  U1.1  U1.24 U1.36 U1.48 R1.2 C1.1 C2.1
GND      8 脚  U1.23 U1.35 U1.47 R2.2 C1.2 C2.2 C3.2 C4.2
NRST     2 脚  U1.7  R1.1
BOOT0    2 脚  U1.44 R2.1
OSC_IN   3 脚  U1.5  X1.1 C3.1
OSC_OUT  3 脚  U1.6  X1.2 C4.1
SWDIO    1 脚  U1.34
SWCLK    1 脚  U1.37
```

ERC 45 条全是 warn、零 error，来源是 35 个脚故意悬空，不是缺陷。

## 六、测试挖出的缺陷与修复

### D1 `createProject` 遇重名静默返回空

- 现象：工程显示名已存在时，`eda.dmt_Project.createProject` 返回 `undefined`，**不报错、不提示重复**；上层拿到 `None` 无从判断。
- 影响：同一工程名第二次生成必失败，而错误信息是“createProject 返回空”，指向 CLI 而非重名，极易误判成 CLI 挂了。
- 修复：`builder.create_project` 改为撞车自动在显示名后追加时间戳重试一次；仍失败才抛，且异常里同时给出显示名与工程名。实际使用的名字记进 `last_friendly` 并在 CLI 输出里提示。
- 验证：第 3 轮特意用重名跑，自动改名后成功。

### D2 失败时不停会话，导致后续每条命令级联超时

- 现象：`cmd_minimal` 原来只在成功路径末尾调 `cli.stop()`；一旦 `build_minimal_system` 抛异常，服务留着，会话停在“createProject 跑到一半”的状态。下一次运行起的新会话里，每条 `invoke` 都排队超时（实测连 `createProject` 都 180 秒超时，返回 `REQUEST_TIMEOUT ... UNKNOWN_OR_STILL_RUNNING`）。
- 影响：一次失败会让后续所有运行一起失败，看起来像“功能时好时坏”。
- 修复：把 `cli.cleanup()` 与 `cli.stop()` 一起放进 `finally`，成败都收尾。
- 验证：修后连续三轮生成，每轮结束 `session list` 为空、`tasklist` 里 lceda 进程数为 0。

### D3 ERC 结果展示把 45 条 warn 铺成 45 个词

- 现象：`ERC 违规 45 条，类型 warn,warn,warn,...`（45 个重复词），没有信息量。
- 修复：`JS_ERC` 改返回按类型聚合的 `counts`，CLI 输出 `ERC 违规 45 条（warn 45）`。

## 七、可复现方式

```bash
cd /d/CubeBridge
python -m unittest discover -s tests -t .
python tools/make_negative_cases.py                 # 派生 6 份坏 ioc + 3 份坏映射表到 out/negative/
python -m cubebridge check samples/s3_spi_key.ioc
python -m cubebridge check out/negative/n6_bad_signal.ioc
python -m cubebridge minimal --timeout 300000       # 真实生成，约 65–75 秒
```

## 八、本次没测的

1. **真实 CubeMX 导出的 `.ioc`**｜三份样例都是手写的，字段集只覆盖用到的那部分。真实文件通常还带 `Mcu.IPx` 之外的 `ProjectManager.*`、`PinsNb` 变体、注释块，解析器可能遇到没预料的行。这是最大的未验证面。
2. 复位按键电路、五外设模板、BOM 导出、`main.h` 反查｜功能尚未实现，无可测。
3. 多芯片、多封装｜映射表只有 F103C8T6 / LQFP48 一份。
4. 网络端口在复杂图形下的可读性｜只做了网表层面的正确性，没做版面评估。
5. 测试残留的 8 个工程仍在 `Documents\LCEDA-Pro\projects`，未清理（约 4.3 MB），等确认后再处理。
