// 探针 25：打开已有最小系统工程，导出整份原理图为 SVG，先看体积与页面
const a = __CLI__.args;

const opened = await eda.dmt_Project.openProject(a.uuid);
if (!opened) throw new Error("openProject 返回 false");
const ready = await eda.dmt_Project.waitForReady(a.uuid, 60000);

const pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
const list = (pages || []).map(function (p) {
    return { uuid: p.uuid, name: p.name, parent: p.schematicUuid || p.parentUuid };
});

// 把每一页都打开一次，确保画布内容已构建
for (const p of list) {
    try {
        const tab = await eda.dmt_EditorControl.openDocument(p.uuid);
        await eda.dmt_EditorControl.waitForDocumentReady(tab);
    } catch (e) {
        // 某一页打不开不影响整份导出，记下来继续
        list[list.indexOf(p)].error = String(e);
    }
}
await eda.sch_Document.waitForAllDocsConsistent();

const svg = await eda.sch_ManufactureData.getExportDocumentFile(
    a.title, "SVG", undefined, "All Schematic");
const text = await svg.text();

return {
    ready: ready,
    pageCount: list.length,
    pages: list,
    fileName: svg.name,
    size: svg.size,
    head: text.slice(0, 240),
    tail: text.slice(-120)
};
