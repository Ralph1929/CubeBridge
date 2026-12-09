/* 探针 08：放置 STM32F103C8T6，回读符号引脚编号
 * 目的：用实测数据回答「立创符号的引脚编号是封装脚号还是符号顺序号」
 */
const items = await eda.lib_Device.search("STM32F103C8T6", undefined, undefined, undefined, 5, 1);
if (!items || !items.length) throw new Error("器件搜不到，放符号无从谈起");

const target = items[0];
const comp = await eda.sch_PrimitiveComponent.create(target, 0, 0);
if (!comp) throw new Error("create 返回空，器件没放上画布");

const pins = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(comp.primitiveId);

const simplified = (pins || []).map((p) => {
    const o = {};
    for (const k of Object.keys(p)) {
        const v = p[k];
        if (v === null || ["string", "number", "boolean"].includes(typeof v)) o[k] = v;
    }
    return o;
});

const pa5 = simplified.filter((p) => String(p.pinName || p.name || "").toUpperCase() === "PA5");
const keys = (simplified[0] && Object.keys(simplified[0])) || [];

return {
    device: target.name,
    lcsc: target.supplierId,
    primitiveId: comp.primitiveId,
    pinCount: simplified.length,
    pinKeys: keys,
    pa5: pa5,
    firstFour: simplified.slice(0, 4)
};
