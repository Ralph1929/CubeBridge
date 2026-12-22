"""原理图生成器：把"要放哪些器件、每只脚接哪个网络"翻译成立创 EDA 的图元操作。

设计取舍说明：
    连线不用长线走线，而是"引脚外拉一小段 + 网络端口/电源标识"。
    原因是 2026-12-09 实测发现导线会在同高度横穿别列引脚时自动生成连接点，
    长走线极易误连；用网络名连接则与几何位置无关，生成结果可预测、可对账。

对外接口：
    Parts.load(path) -> Parts
    Builder(cli)                     # cli 是 EdaCli
    Builder.create_project(name, desc) -> str
    Builder.new_page(project_uuid) -> dict
    Builder.place(part_key, x, y) -> dict
    Builder.attach_net(pid, pin, net, kind) -> dict
    Builder.erc() -> dict
    Builder.netlist() -> dict
    build_minimal_system(cli, project_name) -> dict
"""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

from .eda_cli import EdaCli
from .errors import GenerateError
from .pinmap import normalize_symbol_pin_name

#: 引脚外拉段长度（10mil 为单位），够放一个端口的图形，又不至于撞到隔壁器件
STUB_LENGTH = 60

#: 相邻引脚交错外拉时多出来的长度。实测 20 单位之内两行标签文字仍会叠在一起，
#: 32 单位可以把文字彻底错开，又不会伸到右侧器件列上。
STAGGER_STEP = 32

#: 右侧引脚上电源/地标识的专用外拉长度。这些引脚在符号里成对出现（VDD_2/VSS_2），
#: 按奇偶交错成 60/92 时，3V3 标识的文字仍会落进下面两三行的 SWD 端口里，
#: 实测 PA13 的 SWDIO 被压成 "SWDIO3V3"。统一拉到一个更靠外的列，文字就落在空白区。
POWER_PULL_RIGHT = 150

#: 网络类型到标识形式的对应
NET_KINDS = ("power", "ground", "port")


@dataclass
class PartSpec:
    """器件注册表里的一条：C 号 + 期望的器件名与封装，用于二次校验。"""

    key: str
    cnum: str
    expect_name: str = ""
    expect_footprint: str = ""


class Parts:
    """器件注册表。数据外置，代码里不写死 C 号。"""

    def __init__(self, parts: Dict[str, PartSpec], chip: str):
        self.parts = parts
        self.chip = chip

    @classmethod
    def load(cls, path) -> "Parts":
        source = Path(path)
        if not source.is_file():
            raise GenerateError("找不到器件注册表：{0}".format(source))
        data = json.loads(source.read_text(encoding="utf-8"))
        parts = {}
        for key, item in data.get("parts", {}).items():
            cnum = item.get("cnum", "")
            if not cnum.startswith("C") or not cnum[1:].isdigit():
                raise GenerateError("{0} 的 C 号不合法：{1}".format(key, cnum))
            parts[key] = PartSpec(key=key, cnum=cnum,
                                  expect_name=item.get("expect_name", ""),
                                  expect_footprint=item.get("expect_footprint", ""))
        return cls(parts=parts, chip=data.get("chip", ""))

    def get(self, key: str) -> PartSpec:
        if key not in self.parts:
            raise GenerateError("注册表里没有器件 {0}".format(key))
        return self.parts[key]


# ---------------------------------------------------------------------------
# JS 源码模板：每段都是"函数体"，参数从 __CLI__.args 取
# ---------------------------------------------------------------------------

JS_CREATE_PROJECT = """
const a = __CLI__.args;
const uuid = await eda.dmt_Project.createProject(a.friendly, a.name, undefined, undefined, a.desc, undefined, "eprj3");
// 返回空不是异常：2026-12-09 实测工程显示名重复时 createProject 静默返回 undefined，
// 不抛错也不提示，交给 Python 侧换名重试，别在这里直接 fail 掉。
return { uuid: uuid || null, friendly: a.friendly };
"""

JS_NEW_PAGE = """
const a = __CLI__.args;
const opened = await eda.dmt_Project.openProject(a.uuid);
if (!opened) throw new Error("openProject 返回 false");
const ready = await eda.dmt_Project.waitForReady(a.uuid, 60000);
const sch = await eda.dmt_Schematic.createSchematic();
if (!sch) throw new Error("createSchematic 返回空，工程未成为当前工程？");
const info = await eda.dmt_Schematic.getSchematicInfo(sch);
if (!info || !info.page || !info.page.length) throw new Error("原理图没有页面");
const page = info.page[0].uuid;
const tab = await eda.dmt_EditorControl.openDocument(page);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
return { schematic: sch, page: page, ready: ready };
"""

JS_PLACE = """
const a = __CLI__.args;
const hits = await eda.lib_Device.search(a.key, undefined, undefined, undefined, 20, 1);
if (!hits || !hits.length) throw new Error("搜不到器件：" + a.key);
const dev = hits.find(function (h) { return String(h.supplierId) === a.cnum; });
if (!dev) throw new Error("库里没有 C 号 " + a.cnum + "，搜 " + a.key + " 得 " + hits.length + " 条");
if (a.expectName && String(dev.name) !== a.expectName) {
    throw new Error("器件名不符：库 " + dev.name + " vs 期望 " + a.expectName);
}
const comp = await eda.sch_PrimitiveComponent.create(dev, a.x, a.y);
const pid = String(await comp.primitiveId);
const pins = [];
const list = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(pid);
for (const p of list) {
    pins.push({
        n: String(await p.pinNumber),
        name: String(await p.pinName),
        x: await p.x,
        y: await p.y,
        rot: await p.rotation
    });
}
return { pid: pid, name: dev.name, cnum: dev.supplierId, footprint: dev.footprintName, pins: pins };
"""

JS_ATTACH_NET = """
const a = __CLI__.args;
const list = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(a.pid);
const pins = [];
for (const p of list) {
    pins.push({
        n: String(await p.pinNumber),
        name: String(await p.pinName),
        x: await p.x,
        y: await p.y,
        rot: await p.rotation
    });
}
const pin = a.pinNumber
    ? pins.find(function (p) { return p.n === String(a.pinNumber); })
    : pins.find(function (p) { return p.name === a.pinName; });
if (!pin) throw new Error("器件 " + a.pid + " 上找不到引脚 " + (a.pinName || a.pinNumber));

const dir = pin.rot === 180 ? [-1, 0] : pin.rot === 0 ? [1, 0] : pin.rot === 90 ? [0, 1] : [0, -1];
const sx = pin.x + dir[0] * a.len;
const sy = pin.y + dir[1] * a.len;

// 电源/地标识的文字默认画在图形左侧，右侧引脚用它就会压住符号里的引脚名
// （实测 VDD_2 被压成 "3V2"），所以右侧引脚把标识转 180 度，让文字朝外。
// 但标识文字是纵向偏在导线一侧的：朝下会落到下一行（实测 VDD_2 的 "3V3" 正好压在
// VSS_2 的接地符号上），所以右侧引脚再翻一次，让文字落在导线上方那一侧。
const flagRot = pin.rot === 180 ? 180 : 0;
// 只有网络端口靠"导线命名"来显示网络名；电源/地标识自己带文字，
// 再给导线命名就会在同一处叠出两层字（实测电阻上方出现上下两个 "3V3"）。
// 反过来如果连导线都不命名，端口就一个字都不显示（v7 实测），所以这里按类型分开处理。
await eda.sch_PrimitiveWire.create([[pin.x, pin.y, sx, sy]], a.kind === "port" ? a.net : undefined);
if (a.kind === "power") {
    await eda.sch_PrimitiveComponent.createNetFlag("Power", a.net, sx, sy, flagRot, false);
} else if (a.kind === "ground") {
    await eda.sch_PrimitiveComponent.createNetFlag("Ground", a.net, sx, sy, flagRot, false);
} else {
    // 端口旋转保持与引脚同向：实测对右侧引脚翻 180 度会把文字压进端口图形里（v9 更糟），
    // 所以这里不动，右侧 SWDIO/SWCLK 的文字重影留在已知问题里。
    await eda.sch_PrimitiveComponent.createNetPort("BI", a.net, sx, sy, pin.rot, false);
}
return { net: a.net, pin: pin.n + "/" + pin.name, at: [sx, sy] };
"""

JS_ERC = """
await eda.sch_Document.waitForAllDocsConsistent();
const v = await eda.sch_Drc.check(true, false, true);
const arr = Array.isArray(v) ? v : [v];
const all = arr.map(function (x) { return (x && x.type) || "unknown"; });
const counts = {};
all.forEach(function (t) { counts[t] = (counts[t] || 0) + 1; });
return { count: arr.length, types: Object.keys(counts), counts: counts };
"""

JS_NETLIST = """
await eda.sch_Document.waitForAllDocsConsistent();
const text = await eda.sch_Netlist.getNetlist("PADS");
if (!text) throw new Error("网表为空");
const lines = String(text).split(/\\r?\\n/);
const signals = [];
let cur = null;
for (const ln of lines) {
    if (/^\\*SIGNAL\\*\\s+/.test(ln)) {
        cur = { net: ln.replace(/^\\*SIGNAL\\*\\s+/, "").trim(), pins: [] };
        signals.push(cur);
    } else if (cur && ln.trim() && ln.charAt(0) !== "*") {
        cur.pins = cur.pins.concat(ln.trim().split(/\\s+/));
    }
}
return { signals: signals, raw: String(text).slice(0, 4000) };
"""


def ascii_friendly_name(friendly: str) -> str:
    """把工程显示名压成纯 ASCII，避免中文名让 createProject 卡死。

    2026-12-11 本地回归实测：显示名带中文时，createProject 会 180 秒超时；
    换成 ASCII 名走完全流程只花几秒。CLI 对中文名的处理有缺陷，这里做兜底，
    让调用方传中文也不会踩坑。转换只影响显示名，不影响工程 UUID 和网表。
    """
    safe = friendly.encode("ascii", "ignore").decode("ascii").strip()
    return safe or "CubeBridge"


class Builder:
    """把生成动作按顺序打到当前会话的当前页上。"""

    def __init__(self, cli: EdaCli):
        self.cli = cli
        self.parts = None
        self.last_friendly = None

    def create_project(self, friendly: str, name: str, desc: str = "") -> str:
        """建工程，显示名撞车时自动换名重试一次。

        2026-12-09 回归测试发现：已存在同名工程时 createProject 返回 undefined，
        既不报错也不给重复提示，调用方会误以为 CLI 挂了。这里换名重试，
        并把实际使用的显示名记在 last_friendly，便于日志里对得上。
        2026-12-11 起显示名统一走 ASCII 兜底，避免中文名卡死。
        """
        actual = ascii_friendly_name(friendly)
        for attempt in (1, 2):
            value = self.cli.invoke(JS_CREATE_PROJECT,
                                    {"friendly": actual, "name": name, "desc": desc})
            uuid = value.get("uuid")
            if uuid:
                self.last_friendly = actual
                return uuid
            if attempt == 1:
                actual = "{0}-{1}".format(actual, int(time.time()))
        raise GenerateError("createProject 连续两次返回空，工程名 {0} 可能被占用：{1}"
                            .format(actual, name))

    def new_page(self, project_uuid: str) -> dict:
        return self.cli.invoke(JS_NEW_PAGE, {"uuid": project_uuid})

    def place(self, key: str, x: float, y: float) -> dict:
        if self.parts is None:
            raise GenerateError("没加载器件注册表")
        spec = self.parts.get(key)
        return self.cli.invoke(JS_PLACE, {
            "key": spec.expect_name or spec.cnum,
            "cnum": spec.cnum,
            "expectName": spec.expect_name,
            "x": x, "y": y,
        })

    def attach_net(self, pid: str, pin: str, net: str, kind: str = "port",
                   length: float = None) -> dict:
        if kind not in NET_KINDS:
            raise GenerateError("网络类型只能是 {0}，收到 {1}".format("/".join(NET_KINDS), kind))
        args = {"pid": pid, "net": net, "kind": kind,
                "len": STUB_LENGTH if length is None else length}
        if str(pin).isdigit():
            args["pinNumber"] = str(pin)
        else:
            args["pinName"] = str(pin)
        return self.cli.invoke(JS_ATTACH_NET, args)

    def erc(self) -> dict:
        return self.cli.invoke(JS_ERC)

    def netlist(self) -> dict:
        return self.cli.invoke(JS_NETLIST)


def pick_pin(placed: dict, wanted: str) -> str:
    """在器件引脚里按规范化脚名找引脚号；找不到抛异常，不猜。"""
    for pin in placed["pins"]:
        if normalize_symbol_pin_name(pin["name"]) == wanted.upper():
            return pin["n"]
    names = ", ".join("{0}({1})".format(p["name"], p["n"]) for p in placed["pins"])
    raise GenerateError("器件 {0} 上找不到 {1}；实际引脚：{2}"
                        .format(placed["name"], wanted, names))


def resolve_pin_number(placed: dict, wanted: str, pinmap=None) -> str:
    """把模板里的逻辑脚名解析成符号上的引脚号。

    背景：立创符号的电源脚命名不统一——F103C8T6 用 VDD_1/2/3，
    F407VET6 用多个同名的 VDD。模板脚名来自 CubeMX 库（按重复次数编号
    VDD_1/2/3），直接用名字匹配在 F407 上找不到，或匹配到错误的脚。

    策略：
      1. 逻辑名能在符号上唯一匹配 → 用匹配结果；
      2. 匹配不到（或匹配到多个）→ 用 pinmap 里该逻辑名的物理脚号，
         直接按脚号定位。脚号来自 ST 官方数据库，不是猜测。
    """
    matches = [p for p in placed["pins"]
               if normalize_symbol_pin_name(p["name"]) == wanted.upper()]
    if len(matches) == 1:
        return str(matches[0]["n"])
    if pinmap is not None and wanted in pinmap.pins:
        wanted_no = str(pinmap.pins[wanted].symbol_pin)
        for pin in placed["pins"]:
            if str(pin["n"]) == wanted_no:
                return wanted_no
        # 立创符号可能隐藏电源脚（F407VET6 实测就没有 VDD/VSS 引脚），
        # 这种脚靠符号的隐式电源网络处理，跳过而不是让整个生成失败。
        if wanted.startswith(("VDD", "VSS", "VBAT")):
            return ""
        raise GenerateError("符号 {0} 上没有脚号 {1}（来自芯片库）"
                            .format(placed["name"], wanted_no))
    if matches:
        raise GenerateError("符号 {0} 上有多个脚叫 {1}，但没有芯片库脚号可区分"
                            .format(placed["name"], wanted))
    raise GenerateError("器件 {0} 上找不到 {1}，映射表里也没有对应脚号"
                        .format(placed["name"], wanted))


#: 最小系统要接的网络：脚名 → (网络名, 网络类型)
#: VDDA/VSSA 是 ADC 的独立供电对，数据手册要求必须接到 3V3/GND；
#: 漏接时 ADC 不工作，且 ERC 不一定报 error，所以这里显式接上（2026-12-22 补）。
MINIMAL_MCU_NETS = (
    ("VBAT", "3V3", "power"),
    ("VDD_1", "3V3", "power"),
    ("VDD_2", "3V3", "power"),
    ("VDD_3", "3V3", "power"),
    ("VDDA", "3V3", "power"),
    ("VSS_1", "GND", "ground"),
    ("VSS_2", "GND", "ground"),
    ("VSS_3", "GND", "ground"),
    ("VSSA", "GND", "ground"),
    ("NRST", "NRST", "port"),
    ("BOOT0", "BOOT0", "port"),
    ("PD0", "OSC_IN", "port"),
    ("PD1", "OSC_OUT", "port"),
    ("PA13", "SWDIO", "port"),
    ("PA14", "SWCLK", "port"),
)

#: MCU 摆放位置。A4 图框是 (0,0)–(1170,825)、标题栏占右下角（x>430 且 y>560），
#: 所以绘图区实际可用 x∈[60,1120]、y∈[60,540]。器件原点必须给正值，
#: 用负坐标会直接落到图框外（2026-12-09 导出图片时才发现）。
MINIMAL_MCU_AT = (500, 380)

#: 外围件布局：器件键 → (槽位 x, 槽位 y)，两列分居 MCU 左右
#: 注意 EDA 的 y 轴向上为正，y 值越大在图上越靠上；
#: 标题栏占视觉右下角（x>430 且 y<330），右侧那列必须把 y 抬到 350 以上才不压栏。
#: 2026-12-22 补两只去耦：F103 有 VBAT/VDD_1/2/3 四个供电脚，每脚一只 100nF；
#: VDDA 单独一组，另配一只 100nF（就近放在晶振下方）。左列扩为 6 只。
MINIMAL_LAYOUT = (
    ("res_10k", 180, 100),     # NRST 上拉（左列最下）
    ("res_10k", 180, 180),     # BOOT0 下拉
    ("cap_100n", 180, 260),    # VDD_1 去耦
    ("cap_100n", 180, 340),    # VDD_2 去耦
    ("cap_100n", 180, 420),    # VDD_3 去耦
    ("cap_100n", 180, 500),    # VDDA 去耦（左列最上，避开右侧标题栏）
    ("xtal_8m", 830, 520),     # 8MHz 晶振（右列最上）
    ("cap_22p", 830, 440),     # OSC_IN 负载电容
    ("cap_22p", 830, 360),     # OSC_OUT 负载电容
)

#: 外围件两端接什么：器件键 → (1 脚网络, 2 脚网络)
MINIMAL_PERIPHERAL_NETS = {
    "res_10k@180,100": ("NRST", "3V3"),
    "res_10k@180,180": ("BOOT0", "GND"),
    "cap_100n@180,260": ("3V3", "GND"),
    "cap_100n@180,340": ("3V3", "GND"),
    "cap_100n@180,420": ("3V3", "GND"),
    "cap_100n@180,500": ("3V3", "GND"),
    "xtal_8m@830,520": ("OSC_IN", "OSC_OUT"),
    "cap_22p@830,440": ("OSC_IN", "GND"),
    "cap_22p@830,360": ("OSC_OUT", "GND"),
}

#: 每个网络应有的引脚数，用来对账网表。
#: 不再手写常量：从 MCU 网络表 + 外围件布局直接算出来，避免改了布局忘了改数字。
def compute_expected_pin_count(mcu_nets, layout, peripheral_nets) -> dict:
    counts = {}
    for _, net, _ in mcu_nets:
        counts[net] = counts.get(net, 0) + 1
    for key, x, y in layout:
        slot = "{0}@{1},{2}".format(key, x, y)
        for net in peripheral_nets[slot]:
            counts[net] = counts.get(net, 0) + 1
    return dict(sorted(counts.items()))


MINIMAL_EXPECTED_PIN_COUNT = compute_expected_pin_count(
    MINIMAL_MCU_NETS, MINIMAL_LAYOUT, MINIMAL_PERIPHERAL_NETS)


def net_kind_of(net: str) -> str:
    """按网络名决定用电源标识、地标识还是普通端口。"""
    if net == "3V3":
        return "power"
    if net == "GND":
        return "ground"
    return "port"


@dataclass
class MinimalTemplate:
    """一棵芯片的最小系统模板。所有固定脚都从 CubeMX 库反查，不写死。"""

    chip: str
    mcu_nets: tuple
    layout: tuple
    peripheral_nets: dict
    expected_pin_count: dict

    @property
    def template_pins(self):
        return {pin for pin, _, _ in self.mcu_nets}

    @property
    def template_nets(self):
        return {net for _, net, _ in self.mcu_nets}


#: 默认模板（F103C8T6 LQFP48）：保持历史行为，现有测试与真机结果都基于它
DEFAULT_TEMPLATE = MinimalTemplate(
    chip="STM32F103C8T6",
    mcu_nets=MINIMAL_MCU_NETS,
    layout=MINIMAL_LAYOUT,
    peripheral_nets=MINIMAL_PERIPHERAL_NETS,
    expected_pin_count=MINIMAL_EXPECTED_PIN_COUNT,
)


def minimal_template_from_chip(chip_info) -> MinimalTemplate:
    """从 CubeMX 芯片信息动态生成最小系统模板。

    固定脚（晶振/SWD/NRST/BOOT0/电源/地）由 chipdb 的官方信号解析提供；
    外围件布局沿用 F103 验证过的两列结构，但去耦数量按实际 VDD 组数扩展。
    找不到的固定脚跳过并在模板里留空，不猜、不硬塞 F103 脚名。
    """
    pins = chip_info.minimum_system_pins()
    mcu_nets = []

    # 电源与地：VDD/VSS 按实际组数逐个接，VDDA/VSSA/VBAT 单独接
    for name in pins["vdd"]:
        mcu_nets.append((name, "3V3", "power"))
    for name in pins["vdda"]:
        mcu_nets.append((name, "3V3", "power"))
    for name in pins["vbat"]:
        mcu_nets.append((name, "3V3", "power"))
    for name in pins["vss"]:
        mcu_nets.append((name, "GND", "ground"))
    for name in pins["vssa"]:
        mcu_nets.append((name, "GND", "ground"))

    # 复位、BOOT、晶振、SWD：各有则接，缺失留空（由上层告警）
    if pins["nrst"]:
        mcu_nets.append((pins["nrst"], "NRST", "port"))
    if pins["boot0"]:
        mcu_nets.append((pins["boot0"], "BOOT0", "port"))
    if pins["osc_in"]:
        mcu_nets.append((pins["osc_in"], "OSC_IN", "port"))
    if pins["osc_out"]:
        mcu_nets.append((pins["osc_out"], "OSC_OUT", "port"))
    if pins["swdio"]:
        mcu_nets.append((pins["swdio"], "SWDIO", "port"))
    if pins["swclk"]:
        mcu_nets.append((pins["swclk"], "SWCLK", "port"))

    # 外围件：上拉/下拉/晶振/负载电容固定，去耦按 VDD+VDDA 数量扩展
    layout = [
        ("res_10k", 180, 100),
        ("res_10k", 180, 180),
        ("xtal_8m", 830, 520),
        ("cap_22p", 830, 440),
        ("cap_22p", 830, 360),
    ]
    peripheral_nets = {
        "res_10k@180,100": ("NRST", "3V3"),
        "res_10k@180,180": ("BOOT0", "GND"),
        "xtal_8m@830,520": ("OSC_IN", "OSC_OUT"),
        "cap_22p@830,440": ("OSC_IN", "GND"),
        "cap_22p@830,360": ("OSC_OUT", "GND"),
    }
    decouple_count = len(pins["vdd"]) + len(pins["vdda"])
    for index in range(decouple_count):
        y = 260 + 80 * index
        layout.append(("cap_100n", 180, y))
        peripheral_nets["cap_100n@180,{0}".format(y)] = ("3V3", "GND")

    return MinimalTemplate(
        chip=chip_info.mcu_name,
        mcu_nets=tuple(mcu_nets),
        layout=tuple(layout),
        peripheral_nets=peripheral_nets,
        expected_pin_count=compute_expected_pin_count(
            mcu_nets, layout, peripheral_nets),
    )


def build_minimal_system(cli: EdaCli, parts_path, friendly: str, name: str,
                         template: MinimalTemplate = None, pinmap=None) -> dict:
    """生成最小系统页：电源、地、复位、BOOT0、晶振、SWD 引出。

    template 为空时用 F103 默认模板（历史行为）；传 chipdb 生成的动态模板
    则支持任意 STM32 芯片。返回生成事实与网表对账结论。
    """
    tpl = template or DEFAULT_TEMPLATE
    builder = Builder(cli)
    builder.parts = Parts.load(parts_path)

    project_uuid = builder.create_project(friendly, name, "CubeBridge 最小系统模板")
    page = builder.new_page(project_uuid)

    mcu = builder.place("mcu", MINIMAL_MCU_AT[0], MINIMAL_MCU_AT[1])
    steps: List[dict] = [{"step": "place_mcu", "pid": mcu["pid"], "name": mcu["name"]}]

    # 同一条边上的相邻引脚如果外拉长度一样，网络标签的文字会挤在同一行
    # （实测 VDD_2 与 PA14 两行标签叠成 "SW3V3K"），按同边序号的奇偶把长度交错开。
    targets = []
    skipped_pins = []
    for pin_name, net, kind in tpl.mcu_nets:
        pin_no = resolve_pin_number(mcu, pin_name, pinmap)
        if not pin_no:
            skipped_pins.append(pin_name)   # 符号隐藏的电源脚，靠隐式网络
            continue
        targets.append((pin_no, pin_name, net, kind))

    by_side = {}
    for pin_no, pin_name, net, kind in targets:
        pin_obj = next(p for p in mcu["pins"] if p["n"] == pin_no)
        by_side.setdefault(pin_obj["rot"], []).append((pin_obj["y"], pin_no))
    stagger = {}
    for rot, items in by_side.items():
        items.sort(key=lambda item: -item[0])          # y 轴向上为正，从上往下排
        for index, (_, pin_no) in enumerate(items):
            stagger[pin_no] = STUB_LENGTH + STAGGER_STEP * (index % 2)

    # 右侧的电源/地引脚再往外推一列，避开下面几行的 SWD 端口文字
    for pin_no, pin_name, net, kind in targets:
        if kind not in ("power", "ground"):
            continue
        pin_obj = next(p for p in mcu["pins"] if p["n"] == pin_no)
        if pin_obj["x"] > MINIMAL_MCU_AT[0]:
            stagger[pin_no] = POWER_PULL_RIGHT

    for pin_no, pin_name, net, kind in targets:
        builder.attach_net(mcu["pid"], pin_no, net, kind, stagger[pin_no])
        steps.append({"step": "mcu_net", "pin": pin_name, "pinNo": pin_no, "net": net})

    placed_peripherals = []
    for key, x, y in tpl.layout:
        placed = builder.place(key, x, y)
        placed_peripherals.append({"key": key, "x": x, "y": y, "pid": placed["pid"], "name": placed["name"]})
        slot = "{0}@{1},{2}".format(key, x, y)
        nets = tpl.peripheral_nets[slot]
        for index, net in enumerate(nets, start=1):
            builder.attach_net(placed["pid"], str(index), net, net_kind_of(net))
        steps.append({"step": "peripheral", "key": key, "pid": placed["pid"], "nets": list(nets)})

    erc = builder.erc()
    netlist = builder.netlist()

    actual = {}
    for signal in netlist["signals"]:
        actual[signal["net"]] = len(signal["pins"])

    # 符号隐藏电源脚时（如 F407），期望数要按实际接上的脚重算，
    # 否则拿完整模板数去对账会误报不符合。
    expected_count = compute_expected_pin_count(
        [(n, net, kind) for _, n, net, kind in targets], tpl.layout, tpl.peripheral_nets)

    mismatches = []
    for net, expected in expected_count.items():
        got = actual.get(net)
        if got != expected:
            mismatches.append({"net": net, "expected": expected, "actual": got})

    return {
        "projectUuid": project_uuid,
        "projectFriendly": builder.last_friendly or friendly,
        "page": page,
        "chip": tpl.chip,
        "skippedPins": skipped_pins,
        "mcu": mcu,
        "peripherals": placed_peripherals,
        "steps": steps,
        "erc": erc,
        "nets": {s["net"]: s["pins"] for s in netlist["signals"]},
        "netPinCount": actual,
        "expectedPinCount": expected_count,
        "mismatches": mismatches,
        "ok": not mismatches,
    }


def extra_nets_from_contract(contract, template: MinimalTemplate = None) -> list:
    """从 .ioc 契约里提取需要额外引出的信号。

    最小系统模板自己已经接了电源、地、NRST、BOOT0、晶振、SWD 这些网络，
    这里只取真正来自 CubeMX 用户配置、且还没被模板覆盖的信号。
    命名规则：有 User Label 的 GPIO 用 Label，其它用信号名（如 USART1_TX）。

    返回 [(脚名, 网络名), ...]，按脚名排序保证生成结果可复现。
    """
    tpl = template or DEFAULT_TEMPLATE
    template_pins = tpl.template_pins
    template_nets = tpl.template_nets
    extras = []
    for name, entry in contract.configured_pins().items():
        if name in template_pins:
            continue  # 模板已接，不重复挂
        label = (entry.label or "").strip()
        signal = entry.signal or ""
        is_gpio = signal.startswith("GPIO_")
        if is_gpio and not label:
            continue  # 没起名的普通 GPIO 不引出，避免满屏 GPIO_Output / $1N..
        net = label or signal
        if not net or net in template_nets:
            continue
        extras.append((name, net))
    return sorted(extras)


def build_from_ioc(cli: EdaCli, contract, parts_path, friendly: str, name: str,
                   ioc_source: str = "", template: MinimalTemplate = None,
                   pinmap=None) -> dict:
    """按 .ioc 契约生成原理图：先铺最小系统模板，再补用户配置的信号端口。

    这是赛事"真实接入 .eprj3 工程数据"的主路径：输入是 CubeMX 的 .ioc，
    输出是 EDA 里新建的 .eprj3 工程、DRC 结果和 PADS 网表逐网络对账。
    """
    tpl = template or DEFAULT_TEMPLATE
    result = build_minimal_system(cli, parts_path, friendly, name, template=tpl, pinmap=pinmap)
    extras = extra_nets_from_contract(contract, template=tpl)
    result["iocSource"] = ioc_source
    result["extraNets"] = extras

    if not extras:
        return result

    # 复用已建好的工程与页面，找到 MCU 器件再补挂端口
    builder = Builder(cli)
    builder.parts = Parts.load(parts_path)
    mcu_pid = result["mcu"]["pid"]
    for pin_name, net in extras:
        pin_no = pick_pin(result["mcu"], pin_name)
        builder.attach_net(mcu_pid, pin_no, net, net_kind_of(net), STUB_LENGTH)
        result["steps"].append({"step": "ioc_signal", "pin": pin_name,
                                "pinNo": pin_no, "net": net})

    # 补挂后重新跑 DRC 与网表，保证对账结论反映最终画布
    erc = builder.erc()
    netlist = builder.netlist()
    result["erc"] = erc
    result["nets"] = {s["net"]: s["pins"] for s in netlist["signals"]}
    actual = {s["net"]: len(s["pins"]) for s in netlist["signals"]}
    result["netPinCount"] = actual

    mismatches = []
    for net in result["expectedPinCount"]:
        if actual.get(net) != result["expectedPinCount"][net]:
            mismatches.append({"net": net, "expected": result["expectedPinCount"][net],
                               "actual": actual.get(net)})
    for _, net in extras:
        if net not in actual:
            mismatches.append({"net": net, "expected": 1, "actual": None})
    result["mismatches"] = mismatches
    result["ok"] = not mismatches
    return result
