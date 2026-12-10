# 可运行验收案例（赛事要求的至少 3 个）

这三个案例都是**真跑嘉立创EDA CLI** 的端到端测试：读一份 CubeMX `.ioc`，通过 `lceda-pro invoke` 在 EDA 里建 `.eprj3` 工程、放器件、连线、跑 DRC、导 PADS 网表逐网络对账。结果不是预设的，每次都是当场生成。

## 运行

推荐**逐条运行**（每条命令独立、互不干扰，实测最稳）：

```bash
python -m cubebridge generate samples/s1_minimal.ioc --json
python -m cubebridge generate samples/s2_uart_i2c.ioc --json
python -m cubebridge generate samples/s3_spi_key.ioc --json
```

也可一条命令跑全部三个（需要本机装了嘉立创EDA专业版 ≥4.1.70）：

```bash
python tests/acceptance/run_all.py
```

注意：EDA 客户端在会话停止后进程仍常驻，连续建多个工程时偶发卡住。若 run_all.py 中途卡住，逐条运行即可——赛事验收只需证明每个案例可运行，不要求一键串行。

客户端不在 PATH 时，先用环境变量指一下：

```bash
set LCEDA_PRO_EXE=D:\lceda-pro\lceda-pro.exe     # Windows CMD
export LCEDA_PRO_EXE=/path/to/lceda-pro.exe      # 其它环境
```

## 三个案例

1. 最小系统 `samples/s1_minimal.ioc`：PA5 起名 LED_RUN。应得 9 个网络，LED_RUN 落在 U1.15，网表全对，DRC 无 error。
2. UART+I2C `samples/s2_uart_i2c.ioc`：USART1 的 TX/RX、I2C1 的 SCL/SDA。应得 12 个网络，四个信号分别落在 U1.30/U1.31/U1.42/U1.43，网表全对。
3. SPI+按键 `samples/s3_spi_key.ioc`：SPI1 四线、KEY_MODE、LED_RUN。应得 14 个网络，SPI1_SCK/MOSI/MISO/CS 分别落在 U1.15/U1.17/U1.16/U1.14，网表全对。

每个案例的判定标准统一：进程退出码 0、`ok:true`、`mismatches` 为空、DRC 里 error/fatalError 为 0。

## 注意

每次生成都会在 EDA 默认工程目录下新建一个 `.eprj3` 工程（名字带时间戳，不会覆盖旧工程）。跑完脚本会关掉自己开的 CLI 会话，不动你手动开的 EDA 窗口。
