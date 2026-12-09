/* 探针 20：列出 MCU 全部引脚的坐标/旋转/长度，找出坐标落在 (-85,-25) 的到底是哪些脚
 * 目的：弄清 pin.x/pin.y 是引脚根部还是可连接端点
 */
const resolvePin = async (p) => ({
    n: String(await p.pinNumber),
    name: String(await p.pinName),
    x: await p.x,
    y: await p.y,
    rot: await p.rotation,
    len: await p.pinLength
});

const raw = await eda.sch_PrimitiveComponent.getAll();
const rawList = Array.isArray(raw) ? raw : await raw.getAll();
const comps = [];
for (const c of rawList) {
    const pid = String(await c.primitiveId);
    const pins = [];
    for (const p of await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(pid)) pins.push(await resolvePin(p));
    comps.push({ pid: pid, x: await c.x, y: await c.y, pins: pins });
}

const mcu = comps.find((c) => c.pins.length === 48);
const atPoint = mcu.pins.filter((p) => p.x === -85 && p.y === -25);

/* 把引脚按 x 分组，看左右两列的 x 值，判断哪一列是外侧端点 */
const xs = {};
for (const p of mcu.pins) xs[p.x] = (xs[p.x] || 0) + 1;

return {
    mcuOrigin: [mcu.x, mcu.y],
    xDistribution: xs,
    pinsAtNeg85Neg25: atPoint,
    sample: mcu.pins.filter((p) => ["1", "15", "34", "35", "48"].includes(p.n))
};
