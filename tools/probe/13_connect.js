/* 探针 13：按引脚数识别器件，连线 PA5→电阻 1 脚，再跑 ERC 与网表
 * 判据：48 脚的是 MCU，2 脚的是电阻；连线成功后网表里这两脚必须落在同一网络
 */
const resolvePin = async (p) => ({
    pinNumber: String(await p.pinNumber),
    pinName: String(await p.pinName),
    x: await p.x,
    y: await p.y,
    primitiveId: String(await p.primitiveId)
});

const raw = await eda.sch_PrimitiveComponent.getAll();
const rawList = Array.isArray(raw) ? raw : await raw.getAll();

const comps = [];
for (const c of rawList) {
    const pid = String(await c.primitiveId);
    const x = await c.x;
    const y = await c.y;
    const pins = [];
    for (const p of await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(pid)) pins.push(await resolvePin(p));
    comps.push({ pid: pid, x: x, y: y, pinCount: pins.length, pins: pins });
}

const mcu = comps.find((c) => c.pinCount === 48);
const res = comps.find((c) => c.pinCount === 2);
if (!mcu || !res) throw new Error("识别失败: " + JSON.stringify(comps.map((c) => [c.pid, c.pinCount])));

const pa5 = mcu.pins.find((p) => p.pinName === "PA5");
const r1 = res.pins.find((p) => p.pinNumber === "1");
const a = [mcu.x + pa5.x, mcu.y + pa5.y];
const b = [res.x + r1.x, res.y + r1.y];

const wire = await eda.sch_PrimitiveWire.create([a[0], a[1], b[0], b[1]], "PROBE_PA5");
await eda.sch_Document.waitForAllDocsConsistent();

const v = await eda.sch_Drc.check(true, false, true);
const arr = Array.isArray(v) ? v : [v];
const nl = await eda.sch_Netlist.getNetlist();
const hasNet = nl ? (String(nl).indexOf("PROBE_PA5") >= 0) : false;

return {
    comps: comps.map((c) => [c.pid, c.pinCount]),
    mcuOrigin: [mcu.x, mcu.y],
    resOrigin: [res.x, res.y],
    pa5: [pa5.pinNumber, pa5.pinName, pa5.x, pa5.y],
    resPin1: [r1.pinNumber, r1.pinName, r1.x, r1.y],
    wireFrom: a,
    wireTo: b,
    wireId: String(await wire.primitiveId),
    ercCount: arr.length,
    ercTypes: arr.map((x) => x && x.type),
    netlistLen: nl ? String(nl).length : 0,
    netlistHasNetName: hasNet
};
