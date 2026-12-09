/* 探针 17：确认连线进入网表（PA5 与 R1 同网络），并重跑 ERC */
await eda.sch_Document.waitForAllDocsConsistent();

const v = await eda.sch_Drc.check(true, false, true);
const arr = Array.isArray(v) ? v : [v];

const nlText = await eda.sch_Netlist.getNetlist();
if (!nlText) throw new Error("网表为空");
const nl = JSON.parse(nlText);

const netKeys = nl.nets ? Object.keys(nl.nets) : [];
const hit = [];
for (const k of netKeys) {
    const s = JSON.stringify(nl.nets[k]);
    if (s.indexOf("PA5") >= 0 && s.indexOf("\"1\"") >= 0) hit.push({ net: k, data: nl.nets[k] });
}

return {
    topKeys: Object.keys(nl),
    componentCount: nl.components ? Object.keys(nl.components).length : 0,
    netCount: netKeys.length,
    ercCount: arr.length,
    ercTypes: arr.map((x) => x && x.type),
    wiresTouching: hit.length,
    anyNet: netKeys.slice(0, 3).map((k) => ({ name: k, sample: JSON.stringify(nl.nets[k]).slice(0, 300) }))
};
