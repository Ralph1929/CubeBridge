// 探针 31：等工程树就绪 → 逐页激活 → 导出高分辨率 PNG
// 两个必须做的前置（都是实测踩出来的）：
// 1) open --path 之后工程树要几秒才加载，立刻就取页会拿到空数组；
// 2) 没有激活任何文档时 getExportDocumentFile 会一直挂着（实测 150s 也出不来）。
const a = __CLI__.args;

const info = await eda.dmt_Project.getCurrentProjectInfo();
let state = null;
for (let i = 0; i < 60; i++) {
    state = await eda.dmt_Project.getReadyState();
    const text = JSON.stringify(state);
    if (text.indexOf("ready") >= 0 || text.indexOf("true") >= 0) break;
    await new Promise(function (r) { setTimeout(r, 500); });
}

const pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
if (!pages || !pages.length) {
    throw new Error("工程里没有图页；工程=" + JSON.stringify(info) + " 状态=" + JSON.stringify(state));
}

let active = null;
for (const p of pages) {
    const tab = await eda.dmt_EditorControl.openDocument(p.uuid);
    await eda.dmt_EditorControl.waitForDocumentReady(tab);
    const comps = await eda.sch_PrimitiveComponent.getAll();
    if (!active && comps && comps.length > 0) {
        active = { uuid: p.uuid, name: p.name, components: comps.length };
    }
}
await eda.sch_Document.waitForAllDocsConsistent();
if (!active) throw new Error("所有图页都是空的");

const type = a.type || "PNG";
const file = await eda.sch_ManufactureData.getExportDocumentFile(
    a.title, type,
    type === "PNG"
        ? { theme: "Black on White", lineWidth: "Always 1px", resolution: { width: a.width, height: a.height } }
        : undefined,
    a.scope || "All Schematic");

const buf = await file.arrayBuffer();
const bytes = new Uint8Array(buf);
let bin = "";
const CHUNK = 8192;
for (let i = 0; i < bytes.length; i += CHUNK) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, Math.min(i + CHUNK, bytes.length)));
}

return { fileName: file.name, size: file.size, pageCount: pages.length, active: active, base64: btoa(bin) };
