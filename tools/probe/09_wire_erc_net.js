/* 探针 09：连线 → ERC → 网表
 * 每个阶段单独 try，任一阶段失败也把前面阶段的实测数据带回来
 */
const out = { stages: {} };

const abs = (comp, pin) => {
    const ox = typeof comp.x === "number" ? comp.x : 0;
    const oy = typeof comp.y === "number" ? comp.y : 0;
    return [ox + pin.x, oy + pin.y];
};

/* 阶段一：拿已有 MCU，另放一颗电阻 */
let mcu = null;
let resistor = null;
try {
    const comps = await eda.sch_PrimitiveComponent.getAll();
    const list = Array.isArray(comps) ? comps : await comps.getAll();
    mcu = list.find((c) => String(c.name || "").indexOf("STM32F103C8T6") >= 0) || list[0];

    let hits = await eda.lib_Device.search("C25804", undefined, undefined, undefined, 5, 1);
    if (!hits || !hits.length) hits = await eda.lib_Device.search("0603WAF1002T5E", undefined, undefined, undefined, 5, 1);
    if (!hits || !hits.length) throw new Error("电阻搜不到");

    resistor = await eda.sch_PrimitiveComponent.create(hits[0], 200, 0);
    out.stages.place = { mcu: mcu && mcu.primitiveId, mcuXY: [mcu && mcu.x, mcu && mcu.y], resistor: resistor && resistor.primitiveId, resistorXY: [resistor.x, resistor.y], resistorName: hits[0].name, resistorLcsc: hits[0].supplierId };
} catch (e) {
    out.stages.place = { error: String((e && e.message) || e) };
}

/* 阶段二：PA5 与电阻 1 脚之间拉一根线 */
let wire = null;
try {
    const mcuPins = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(mcu.primitiveId);
    const rPins = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(resistor.primitiveId);
    const pa5 = mcuPins.find((p) => p.pinName === "PA5");
    const r1 = rPins.find((p) => p.pinNumber === "1") || rPins[0];
    if (!pa5 || !r1) throw new Error("取不到引脚");

    const a = abs(mcu, pa5);
    const b = abs(resistor, r1);
    wire = await eda.sch_PrimitiveWire.create([a[0], a[1], b[0], b[1]], "PROBE_PA5");
    out.stages.wire = { from: a, to: b, wireId: wire && wire.primitiveId, net: wire && wire.net, mcuPinXY: [pa5.x, pa5.y], resPinXY: [r1.x, r1.y] };
} catch (e) {
    out.stages.wire = { error: String((e && e.message) || e) };
}

/* 阶段三：ERC */
try {
    await eda.sch_Document.waitForAllDocsConsistent();
    const v = await eda.sch_Drc.check(true, false, true);
    const arr = Array.isArray(v) ? v : [v];
    out.stages.erc = { count: arr.length, sample: arr.slice(0, 5).map((x) => (typeof x === "string" ? x : { type: x.type, title: x.title, message: x.message, description: x.description })) };
} catch (e) {
    out.stages.erc = { error: String((e && e.message) || e) };
}

/* 阶段四：网表 */
try {
    const nl = await eda.sch_Netlist.getNetlist();
    out.stages.netlist = { type: typeof nl, length: nl ? String(nl).length : 0, head: nl ? String(nl).slice(0, 800) : "" };
} catch (e) {
    out.stages.netlist = { error: String((e && e.message) || e) };
}

return out;
