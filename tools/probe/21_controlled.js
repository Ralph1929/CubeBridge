/* 探针 21：受控实验——新页面，MCU 与电阻错开摆放，走一条不横穿任何引脚的折线
 * 判据：PADS 网表里 PA5(U1.15) 与电阻 1 脚必须落在同一个 *SIGNAL* 段
 */
const resolvePin = async (p) => ({
    n: String(await p.pinNumber),
    name: String(await p.pinName),
    x: await p.x,
    y: await p.y,
    rot: await p.rotation,
    len: await p.pinLength
});

/* 1. 新页面 */
const schUuid = await eda.dmt_Schematic.createSchematic();
const schInfo = await eda.dmt_Schematic.getSchematicInfo(schUuid);
const pageUuid = schInfo.page[0].uuid;
const tabId = await eda.dmt_EditorControl.openDocument(pageUuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId);

/* 2. 放 MCU(0,0) 与电阻(0,-200) */
const mcuDev = (await eda.lib_Device.search("STM32F103C8T6", undefined, undefined, undefined, 3, 1))[0];
const resDev = (await eda.lib_Device.search("C25804", undefined, undefined, undefined, 3, 1))[0];
if (!mcuDev || !resDev) throw new Error("器件搜不到");

const mcu = await eda.sch_PrimitiveComponent.create(mcuDev, 0, 0);
const res = await eda.sch_PrimitiveComponent.create(resDev, 0, -200);

const mcuPins = [];
for (const p of await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(await mcu.primitiveId)) mcuPins.push(await resolvePin(p));
const resPins = [];
for (const p of await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(await res.primitiveId)) resPins.push(await resolvePin(p));

const pa5 = mcuPins.find((p) => p.name === "PA5");
const r1 = resPins.find((p) => p.n === "1");

/* 3. 引脚外侧端点：左侧脚(rot=180)向外是 x-len，右侧脚向外是 x+len */
const outer = (p) => (p.rot === 180 ? [p.x - p.len, p.y] : p.rot === 0 ? [p.x + p.len, p.y] : [p.x, p.y]);

const a = outer(pa5);
const b = outer(r1);

/* 走线：先竖直再水平，x=-95 一列没有别的引脚，y=-200 一行只有电阻脚 */
const wire = await eda.sch_PrimitiveWire.create([a[0], a[1], a[0], -200, b[0], -200]);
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

return {
    pageUuid: pageUuid,
    resPins: resPins,
    pa5: pa5,
    aUsed: a,
    bUsed: b,
    wireId: String(await wire.primitiveId),
    signals: signals
};
