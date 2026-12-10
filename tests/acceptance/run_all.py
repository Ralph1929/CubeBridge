#!/usr/bin/env python3
"""一条命令跑完三个端到端验收案例，逐条打印判定。

真实接入嘉立创EDA CLI：每个案例都会起会话、建 .eprj3 工程、放器件、连线、
跑 DRC、导 PADS 网表对账。不是预设结果的演示。

用法：python tests/acceptance/run_all.py
退出码：0 三个全过；1 有案例不过；2 环境不具备（EDA 未装或 .ioc 缺失）。
"""

import json
import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]


def log(message):
    """立即输出，管道下也不缓冲，便于看到每个案例的进度。"""
    print(message, flush=True)


def stop_all_sessions():
    """停掉所有 CLI 会话并等到真正清空。

    stop 返回 "stopping" 是异步的，立刻开下一个会话会让 invoke 排队卡死。
    这是 2026-12-10 实测踩到的坑。
    """
    try:
        from cubebridge.eda_cli import EdaCli
        exe = EdaCli.detect()
    except Exception:
        return
    subprocess.run([str(exe), "stop"], capture_output=True, timeout=30)
    for _ in range(20):
        time.sleep(0.3)
        try:
            out = subprocess.run([str(exe), "session", "list"], capture_output=True,
                                 text=True, encoding="utf-8", errors="replace", timeout=10).stdout
            if not out.strip() or "{" not in out:
                continue
            value = json.loads(out[out.find("{"):]).get("value", [])
            if not value:
                break
        except Exception:
            break
    time.sleep(2)

CASES = [
    {
        "name": "minimal",
        "ioc": "samples/s1_minimal.ioc",
        "expect_nets": 9,
        "expect_extra": {"LED_RUN": "U1.15"},
    },
    {
        "name": "uart_i2c",
        "ioc": "samples/s2_uart_i2c.ioc",
        "expect_nets": 12,
        "expect_extra": {
            "USART1_TX": "U1.30", "USART1_RX": "U1.31",
            "I2C1_SCL": "U1.42", "I2C1_SDA": "U1.43",
        },
    },
    {
        "name": "spi_key",
        "ioc": "samples/s3_spi_key.ioc",
        "expect_nets": 14,
        "expect_extra": {
            "SPI1_SCK": "U1.15", "SPI1_MOSI": "U1.17",
            "SPI1_MISO": "U1.16", "SPI1_CS_FLASH": "U1.14",
            "KEY_MODE": "U1.18", "LED_RUN": "U1.2",
        },
    },
]


def run_case(case):
    """跑一个案例，返回 (是否通过, 说明文字)。"""
    stamp = str(int(time.time() * 1000))[-8:]
    # 工程名与 friendly 名必须用纯 ASCII：实测中文或 "+" 会让 createProject 卡住不返回
    cmd = [
        sys.executable, "-m", "cubebridge", "generate", case["ioc"],
        "--name", "cbaccept-{0}-{1}".format(case["name"], stamp),
        "--friendly", "CBAccept{0}".format(case["name"].replace("_", "")),
        "--json",
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300)
    if proc.returncode not in (0, 1):
        return False, "命令退出码 {0}：{1}".format(proc.returncode, proc.stderr.strip()[:200])
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return False, "结果不是 JSON：{0}".format(exc)

    reasons = []
    if not data.get("ok"):
        reasons.append("ok=false")
    if data.get("mismatches"):
        reasons.append("网表对账失败：{0}".format(data["mismatches"]))
    counts = data.get("erc", {}).get("counts", {}) or {}
    hard = sum(counts.get(k, 0) for k in ("error", "fatalError"))
    if hard:
        reasons.append("DRC 有 {0} 条 error".format(hard))
    nets = data.get("nets", {})
    if len(nets) != case["expect_nets"]:
        reasons.append("网络数 {0}，期望 {1}".format(len(nets), case["expect_nets"]))
    for net, pin in case["expect_extra"].items():
        got = nets.get(net)
        if got != [pin]:
            reasons.append("{0} 落在 {1}，期望 {2}".format(net, got, pin))

    detail = "网络 {0} 个，DRC {1} 条，工程 {2}".format(
        len(nets), data.get("erc", {}).get("count"), data.get("projectUuid", "")[:12])
    return (not reasons), detail + ("；" + "；".join(reasons) if reasons else "")


def main():
    sys.path.insert(0, str(ROOT))
    log("CubeBridge 端到端验收（真实接入嘉立创EDA CLI）")
    log("=" * 60)
    stop_all_sessions()  # 开跑前先清掉遗留会话
    passed = 0
    for index, case in enumerate(CASES, start=1):
        ioc = ROOT / case["ioc"]
        if not ioc.is_file():
            log("  SKIP {0}：找不到 {1}".format(case["name"], ioc))
            continue
        log("  运行中 {0}. {1} …".format(index, case["name"]))
        try:
            ok, detail = run_case(case)
        except Exception as exc:
            ok, detail = False, "异常：{0}".format(exc)
        log("  {0} {1}. {2}｜{3}".format("PASS" if ok else "FAIL", index,
                                         case["name"], detail))
        passed += 1 if ok else 0
        stop_all_sessions()  # 案例间彻底清会话，避免 invoke 排队卡死

    log("=" * 60)
    log("结果：{0}/{1} 通过".format(passed, len(CASES)))
    return 0 if passed == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
