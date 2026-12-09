/* 探针 16：正交折线连线——原理图导线只接受水平/垂直段 */
const out = {};

/* 试验一：纯水平 + 纯垂直的折线，从 PA5(-85,-25) 到 R1(180,0) */
try {
    const w = await eda.sch_PrimitiveWire.create([-85, -25, 180, -25, 180, 0]);
    out.orthogonal = { ok: true, id: String(await w.primitiveId), net: await w.net };
} catch (e) {
    out.orthogonal = { ok: false, msg: String((e && e.message) || e) };
}

/* 试验二：只拉一段水平线，从 PA5 往右 40，确认单脚起笔可行 */
try {
    const w2 = await eda.sch_PrimitiveWire.create([-85, -25, -45, -25]);
    out.oneSegment = { ok: true, id: String(await w2.primitiveId) };
} catch (e) {
    out.oneSegment = { ok: false, msg: String((e && e.message) || e) };
}

return out;
