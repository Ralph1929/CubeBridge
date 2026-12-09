/* 探针 14：分离故障——先在空白处拉一根孤立线，判断是机制问题还是坐标问题 */
const out = {};

try {
    const w = await eda.sch_PrimitiveWire.create([100, -200, 200, -200]);
    out.freeWire = { ok: true, id: String(await w.primitiveId) };
} catch (e) {
    out.freeWire = { ok: false, msg: String((e && e.message) || e) };
}

/* 再试一次单点起笔的短线段，贴着 MCU 引脚端点 */
try {
    const raw = await eda.sch_PrimitiveComponent.getAll();
    const rawList = Array.isArray(raw) ? raw : await raw.getAll();
    const info = [];
    for (const c of rawList) {
        const pid = String(await c.primitiveId);
        const pins = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(pid);
        info.push({ pid: pid, x: await c.x, y: await c.y, pinCount: pins.length });
    }
    out.comps = info;
} catch (e) {
    out.comps = { err: String((e && e.message) || e) };
}

return out;
