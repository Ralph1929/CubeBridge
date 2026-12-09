// 探针 29：导出高分辨率 PNG（黑字白底），用于人眼查看
const a = __CLI__.args;

await eda.sch_Document.waitForAllDocsConsistent();

const file = await eda.sch_ManufactureData.getExportDocumentFile(
    a.title, "PNG",
    { theme: "Black on White", lineWidth: "Always 1px", resolution: { width: a.width, height: a.height } },
    "All Schematic");

const buf = await file.arrayBuffer();
const bytes = new Uint8Array(buf);
let bin = "";
const CHUNK = 8192;
for (let i = 0; i < bytes.length; i += CHUNK) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, Math.min(i + CHUNK, bytes.length)));
}

return { fileName: file.name, size: file.size, base64: btoa(bin) };
