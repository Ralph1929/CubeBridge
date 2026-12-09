/* 探针 19：取 PADS 与 Allegro 网表全文，判断 PA5 与 R1.1 是否同网络 */
const pads = await eda.sch_Netlist.getNetlist("PADS");
const allegro = await eda.sch_Netlist.getNetlist("Allegro");

/* 顺便把当前网络名与连接关系按 PADS 的 *SIGNAL* 段落拆出来 */
const signals = [];
const lines = String(pads).split(/\r?\n/);
let cur = null;
for (const ln of lines) {
    if (/^\*SIGNAL\*\s+/.test(ln)) {
        cur = { net: ln.replace(/^\*SIGNAL\*\s+/, "").trim(), pins: [] };
        signals.push(cur);
    } else if (cur && ln.trim() && !ln.startsWith("*")) {
        cur.pins.push(ln.trim());
    }
}

return { pads: String(pads).replace(/\s+/g, " ").slice(0, 600), allegro: String(allegro).replace(/\s+/g, " ").slice(0, 600), signals: signals };
