/* 探针 24：找 22pF 贴片电容的 C 号 */
const tries = ["22pF", "CL05C220JB5NNNC", "0402 22pF"];
const out = {};

for (const k of tries) {
    try {
        const hits = await eda.lib_Device.search(k, undefined, undefined, undefined, 5, 1);
        out[k] = (hits || []).map((h) => ({ c: h.supplierId, name: h.name, fp: h.footprintName }));
    } catch (e) {
        out[k] = String((e && e.message) || e);
    }
}

return out;
