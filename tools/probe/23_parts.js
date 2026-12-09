/* 探针 23：批量确认最小系统要用的器件 C 号是否都在本地库里 */
const keys = ["C25804", "C14663", "C1590", "C12674", "8MHz 晶振", "C15849", "C165948"];
const out = {};

for (const k of keys) {
    try {
        const hits = await eda.lib_Device.search(k, undefined, undefined, undefined, 3, 1);
        out[k] = (hits || []).map((h) => ({ c: h.supplierId, name: h.name, fp: h.footprintName }));
    } catch (e) {
        out[k] = { error: String((e && e.message) || e) };
    }
}

return out;
