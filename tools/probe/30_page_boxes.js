// 探针 30：列出全部图页 → 逐页激活 → 报每页器件数、器件包围盒与图页信息
const pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
const out = [];

for (const p of pages || []) {
    let box = null;
    let comps = 0;
    try {
        const tab = await eda.dmt_EditorControl.openDocument(p.uuid);
        await eda.dmt_EditorControl.waitForDocumentReady(tab);
        const all = await eda.sch_PrimitiveComponent.getAll();
        comps = (all || []).length;
        const xs = [];
        const ys = [];
        for (const c of all || []) {
            const x = await c.x;
            const y = await c.y;
            if (typeof x === "number" && typeof y === "number") {
                xs.push(x);
                ys.push(y);
            }
        }
        if (xs.length) {
            box = {
                minX: Math.min.apply(null, xs), maxX: Math.max.apply(null, xs),
                minY: Math.min.apply(null, ys), maxY: Math.max.apply(null, ys)
            };
        }
    } catch (e) {
        out.push({ uuid: p.uuid, name: p.name, error: String(e) });
        continue;
    }
    out.push({
        uuid: p.uuid,
        name: p.name,
        schematicUuid: p.schematicUuid,
        components: comps,
        box: box,
        raw: { width: p.width, height: p.height, paperSize: p.paperSize, size: p.size }
    });
}

return { pageCount: out.length, pages: out };
