/* 探针 15：确认引脚坐标是绝对还是相对，并用两种口径各拉一次线，看哪个成立 */
const resolvePin = async (p) => ({
    pinNumber: String(await p.pinNumber),
    pinName: String(await p.pinName),
    x: await p.x,
    y: await p.y
});

const raw = await eda.sch_PrimitiveComponent.getAll();
const rawList = Array.isArray(raw) ? raw : await raw.getAll();

let mcu = null;
let res = null;
for (const c of rawList) {
    const pid = String(await c.primitiveId);
    const pins = [];
    for (const p of await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(pid)) pins.push(await resolvePin(p));
    const item = { pid: pid, x: await c.x, y: await c.y, pins: pins };
    if (pins.length === 48) mcu = item;
    if (pins.length === 2) res = item;
}

const pa5 = mcu.pins.find((p) => p.pinName === "PA5");
const r1 = res.pins.find((p) => p.pinNumber === "1");

const out = {
    resOrigin: [res.x, res.y],
    resPins: res.pins,
    pa5Raw: pa5
};

/* 口径 A：引脚坐标是相对，需叠加器件原点 */
const aAbs = [mcu.x + pa5.x, mcu.y + pa5.y];
const bAbs = [res.x + r1.x, res.y + r1.y];
try {
    const w = await eda.sch_PrimitiveWire.create([aAbs[0], aAbs[1], bAbs[0], bAbs[1]]);
    out.tryRelative = { ok: true, from: aAbs, to: bAbs, id: String(await w.primitiveId) };
} catch (e) {
    out.tryRelative = { ok: false, from: aAbs, to: bAbs, msg: String((e && e.message) || e) };
}

/* 口径 B：引脚坐标已是绝对 */
try {
    const w2 = await eda.sch_PrimitiveWire.create([pa5.x, pa5.y, r1.x, r1.y]);
    out.tryAbsolute = { ok: true, from: [pa5.x, pa5.y], to: [r1.x, r1.y], id: String(await w2.primitiveId) };
} catch (e) {
    out.tryAbsolute = { ok: false, from: [pa5.x, pa5.y], to: [r1.x, r1.y], msg: String((e && e.message) || e) };
}

return out;
