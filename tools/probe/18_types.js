/* 探针 18：逐个网表类型试导，找带连接关系的那一种 */
const types = ["JLCEDA", "Protel2", "PADS", "Allegro", "EasyEDA", "DISA"];
const out = {};

for (const t of types) {
    try {
        const txt = await eda.sch_Netlist.getNetlist(t);
        const s = txt ? String(txt) : "";
        out[t] = {
            len: s.length,
            hasPA5: s.indexOf("PA5") >= 0,
            head: s.slice(0, 220).replace(/\s+/g, " ")
        };
    } catch (e) {
        out[t] = { error: String((e && e.message) || e) };
    }
}

return out;
