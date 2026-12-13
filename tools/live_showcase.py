# -*- coding: utf-8 -*-
"""在当前 GUI 窗口会话里逐段生成最小系统，每个阶段截图一张，展示完整过程。

与 build_minimal_system 的顺序完全一致，只是拆开执行并在阶段间截图。
不新建工程（直接在当前打开的图纸上画），跑完不 stop 会话、不关窗口。
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cubebridge.eda_cli import EdaCli
from cubebridge.builder import (
    Builder, Parts, pick_pin, net_kind_of,
    MINIMAL_MCU_AT, MINIMAL_MCU_NETS, MINIMAL_LAYOUT,
    MINIMAL_PERIPHERAL_NETS, STUB_LENGTH, STAGGER_STEP, POWER_PULL_RIGHT,
)

# 会话 ID 从命令行参数 / 环境变量取，默认回退到 2026-12-11 演示窗口（通常已失效）。
# 先用 `lceda-pro.exe session list` 找 headless:false 的窗口会话 ID 再传入。
SID = (sys.argv[1] if len(sys.argv) > 1 else
       os.environ.get("LCEDA_SID") or
       "5e2484a4-d1e5-45bb-b6f9-7f3e0e3282cd")
SHOT_DIR = Path(__file__).resolve().parent.parent / "out" / "showcase2"
SHOT_DIR.mkdir(parents=True, exist_ok=True)


def shot(name):
    path = SHOT_DIR / name
    subprocess.run(["node", "tools/cdp.js", "shot", str(path)],
                   cwd=str(Path(__file__).resolve().parent.parent),
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("  [shot]", name, flush=True)


def main():
    cli = EdaCli()
    cli.session_id = SID
    cli._owned_session = False          # 别在 cleanup 时 stop 掉 GUI 会话

    # 0) 清空当前图纸上的残留元件
    print("[0] 清空当前图纸", flush=True)
    cli.invoke("""
var comps = await eda.sch_PrimitiveComponent.getAll();
for (var c of (comps || [])) { await eda.sch_PrimitiveComponent.delete(await c.primitiveId); }
return { cleared: comps ? comps.length : 0 };
""")
    time.sleep(1)
    shot("00-空白图纸.png")

    b = Builder(cli)
    b.parts = Parts.load(Path(__file__).resolve().parent.parent / "data" / "parts_f103c8t6.json")

    # 1) 放 MCU
    print("[1] 放置 STM32F103C8T6", flush=True)
    mcu = b.place("mcu", MINIMAL_MCU_AT[0], MINIMAL_MCU_AT[1])
    time.sleep(1)
    shot("01-MCU已放置.png")

    # 2) 接 MCU 电源/地
    print("[2] 接电源与地", flush=True)
    power_nets = [t for t in MINIMAL_MCU_NETS if t[2] in ("power", "ground")]
    for pin_name, net, kind in power_nets:
        b.attach_net(mcu["pid"], pick_pin(mcu, pin_name), net, kind, POWER_PULL_RIGHT)
    time.sleep(1)
    shot("02-电源与地.png")

    # 3) 接 MCU 信号（NRST/BOOT0/OSC/SWD）
    print("[3] 接信号网络", flush=True)
    signal_nets = [t for t in MINIMAL_MCU_NETS if t[2] == "port"]
    for pin_name, net, kind in signal_nets:
        b.attach_net(mcu["pid"], pick_pin(mcu, pin_name), net, kind, STUB_LENGTH)
    time.sleep(1)
    shot("03-信号网络.png")

    # 4) 放外围器件
    print("[4] 放置外围器件", flush=True)
    placed_peripherals = []
    for key, x, y in MINIMAL_LAYOUT:
        placed = b.place(key, x, y)
        placed_peripherals.append((key, x, y, placed))
    time.sleep(1)
    shot("04-外围器件.png")

    # 5) 接外围器件网络
    print("[5] 接外围网络", flush=True)
    for key, x, y, placed in placed_peripherals:
        slot = "{0}@{1},{2}".format(key, x, y)
        nets = MINIMAL_PERIPHERAL_NETS[slot]
        for index, net in enumerate(nets, start=1):
            b.attach_net(placed["pid"], str(index), net, net_kind_of(net))
    time.sleep(1)
    shot("05-全部连线.png")

    # 6) DRC + 网表对账
    print("[6] DRC 与网表对账", flush=True)
    erc = b.erc()
    netlist = b.netlist()
    result = {
        "ok": True,
        "mcu": mcu["name"],
        "peripherals": [p[3]["name"] for p in placed_peripherals],
        "erc": erc,
        "netCount": len(netlist["signals"]),
        "nets": {s["net"]: s["pins"] for s in netlist["signals"]},
    }
    (SHOT_DIR / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    time.sleep(1)
    shot("06-完成全图.png")
    print("RESULT", json.dumps({"erc": erc, "netCount": len(netlist["signals"])}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
