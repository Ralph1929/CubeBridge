/* 探针 11：先把器件对象的惰性字段解析出来，再取引脚、连线 */
const resolveComp = async (c) => ({
    primitiveId: await c.primitiveId,
    name: await c.name,
    designator: await c.designator,
    x: await c.x,
    y: await c.y
});

const resolvePin = async (p) => ({
    pinNumber: String(await p.pinNumber),
    pinName: String(await p.pinName),
    x: await p.x,
    y: await p.y,
    primitiveId: await p.primitiveId
});

const raw = await eda.sch_PrimitiveComponent.getAll();
const rawList = Array.isArray(raw) ? raw : await raw.getAll();
const comps = [];
for (const c of rawList) comps.push(await resolveComp(c));

const mcu = comps.find((c) => String(c.name).indexOf("STM32F103C8T6") >= 0);
const res = comps.find((c) => String(c.name).indexOf("0603WAF1002T5E") >= 0);
if (!mcu || !res) throw new Error("器件没找全: " + JSON.stringify(comps.map((c) => c.name)));

const mcuPins = [];
for (const p of await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(mcu.primitiveId)) mcuPins.push(await resolvePin(p));
const resPins = [];
for (const p of await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(res.primitiveId)) resPins.push(await resolvePin(p));

const pa5 = mcuPins.find((p) => p.pinName === "PA5");
const r1 = resPins.find((p) => p.pinNumber === "1") || resPins[0];
if (!pa5 || !r1) throw new Error("取不到引脚: mcu=" + mcuPins.length + " res=" + resPins.length);

const a = [mcu.x + pa5.x, mcu.y + pa5.y];
const b = [res.x + r1.x, res.y + r1.y];
const wire = await eda.sch_PrimitiveWire.create([a[0], a[1], b[0], b[1]], "PROBE_PA5");

return {
    comps: comps.map((c) => ({ name: c.name, pid: c.primitiveId, xy: [c.x, c.y] })),
    mcuPinCount: mcuPins.length,
    pa5: pa5,
    resPin1: r1,
    from: a,
    to: b,
    wireId: await wire.primitiveId,
    wireNet: await wire.net
};
