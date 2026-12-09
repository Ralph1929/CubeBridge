/* 探针 10：修正引脚读取方式后重新连线
 * ISCH_PrimitiveComponentPin 的字段是惰性的（对象带 async:true），必须逐字段 await
 */
const resolvePin = async (p) => ({
    pinNumber: await p.pinNumber,
    pinName: await p.pinName,
    x: await p.x,
    y: await p.y,
    primitiveId: await p.primitiveId
});

const comps = await eda.sch_PrimitiveComponent.getAll();
const list = Array.isArray(comps) ? comps : await comps.getAll();

const mcuId = "780c4c2afe8ccff7";
const resId = "f99b7a8e4212cff4";

const mcu = list.find((c) => String(c.primitiveId) === mcuId) || list[0];
const res = list.find((c) => String(c.primitiveId) === resId) || list[1];

const mcuPins = await Promise.all((await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(mcu.primitiveId)).map(resolvePin));
const resPins = await Promise.all((await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(res.primitiveId)).map(resolvePin));

const pa5 = mcuPins.find((p) => String(p.pinName) === "PA5");
const r1 = resPins.find((p) => String(p.pinNumber) === "1") || resPins[0];
if (!pa5 || !r1) throw new Error("取不到引脚：mcuPins=" + mcuPins.length + " resPins=" + resPins.length);

const ox1 = (await mcu.x) || 0;
const oy1 = (await mcu.y) || 0;
const ox2 = (await res.x) || 0;
const oy2 = (await res.y) || 0;

const a = [ox1 + pa5.x, oy1 + pa5.y];
const b = [ox2 + r1.x, oy2 + r1.y];

const wire = await eda.sch_PrimitiveWire.create([a[0], a[1], b[0], b[1]], "PROBE_PA5");

return {
    mcuOrigin: [ox1, oy1],
    resOrigin: [ox2, oy2],
    pa5: pa5,
    resPin1: r1,
    from: a,
    to: b,
    wireId: wire && wire.primitiveId,
    wireNet: wire && wire.net
};
