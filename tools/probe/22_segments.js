/* 探针 22：用正确的段数组格式连线，并把网络名写死
 * 电阻放 MCU 左侧正对 PA5 的高度，走一根水平线，不与任何其它引脚同高
 */
const resolvePin = async (p) => ({
    n: String(await p.pinNumber),
    name: String(await p.pinName),
    x: await p.x,
    y: await p.y,
    rot: await p.rotation,
    len: await p.pinLength
});

const schUuid = await eda.dmt_Schematic.createSchematic();
const schInfo = await eda.dmt_Schematic.getSchematicInfo(schUuid);
const pageUuid = schInfo.page[0].uuid;
const tabId = await eda.dmt_EditorControl.openDocument(pageUuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId);

const mcuDev = (await eda.lib_Device.search("STM32F103C8T6", undefined, undefined, undefined, 3, 1))[0];
const resDev = (await eda.lib_Device.search("C25804", undefined, undefined, undefined, 3, 1))[0];

const mcu = await eda.sch_PrimitiveComponent.create(mcuDev, 0, 0);
const res = await eda.sch_PrimitiveComponent.create(resDev, -400, -25);

const mcuPins = [];
for (const p of await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(await mcu.primitiveId)) mcuPins.push(await resolvePin(p));
const resPins = [];
for (const p of await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(await res.primitiveId)) resPins.push(await resolvePin(p));

const pa5 = mcuPins.find((p) => p.name === "PA5");
const r1 = resPins.find((p) => p.n === "2");

/* 水平单段：从 PA5 左侧端点直连电阻靠 MCU 一侧的脚 */
const wire = await eda.sch_PrimitiveWire.create([[pa5.x, pa5.y, r1.x, r1.y]], "PROBE_NET");

const netRead = wire && wire.getState_Net ? wire.getState_Net() : null;
const lineRead = wire && wire.getState_Line ? wire.getState_Line() : null;

await eda.sch_Document.waitForAllDocsConsistent();
const pads = String(await eda.sch_Netlist.getNetlist("PADS"));
const lines = pads.split(/\r?\n/);
const signals = [];
let cur = null;
for (const ln of lines) {
    if (/^\*SIGNAL\*\s+/.test(ln)) {
        cur = { net: ln.replace(/^\*SIGNAL\*\s+/, "").trim(), pins: [] };
        signals.push(cur);
    } else if (cur && ln.trim() && !ln.startsWith("*")) {
        cur.pins.push(ln.trim());
    }
}

const v = await eda.sch_Drc.check(true, false, true);

return {
    pa5: pa5,
    r1: r1,
    netRead: netRead,
    lineRead: lineRead,
    signals: signals,
    ercCount: (Array.isArray(v) ? v : [v]).length,
    padsHead: pads.replace(/\s+/g, " ").slice(0, 400)
};
