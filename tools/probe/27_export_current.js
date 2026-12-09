// 探针 27：工程已由 open --path 打开，列出页并导出整份 SVG
const a = __CLI__.args;

await eda.dmt_Schematic.getCurrentSchematicInfo();
const pages = await eda.dmt_Schematic.getCurrentSchematicAllSchematicPagesInfo();
const list = (pages || []).map(function (p) {
    return { uuid: p.uuid, name: p.name };
});

for (const p of list) {
    try {
        const tab = await eda.dmt_EditorControl.openDocument(p.uuid);
        await eda.dmt_EditorControl.waitForDocumentReady(tab);
    } catch (e) {
        // 单页打不开不影响整份导出
    }
}
await eda.sch_Document.waitForAllDocsConsistent();

const svg = await eda.sch_ManufactureData.getExportDocumentFile(
    a.title, "SVG", undefined, "All Schematic");
const text = await svg.text();

return {
    pageCount: list.length,
    pages: list,
    fileName: svg.name,
    size: svg.size,
    head: text.slice(0, 200),
    tail: text.slice(-80),
    hasPA5: text.indexOf("PA5") >= 0,
    svgText: text
};
