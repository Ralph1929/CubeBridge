// 探针 28：导出整份原理图，以 base64 取回原始字节（多页时是 zip）
const a = __CLI__.args;

await eda.sch_Document.waitForAllDocsConsistent();

const file = await eda.sch_ManufactureData.getExportDocumentFile(
    a.title, a.type || "SVG", undefined, "All Schematic");

const buf = await file.arrayBuffer();
const bytes = new Uint8Array(buf);
let bin = "";
const CHUNK = 8192;
for (let i = 0; i < bytes.length; i += CHUNK) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, Math.min(i + CHUNK, bytes.length)));
}
const b64 = btoa(bin);

return {
    fileName: file.name,
    size: file.size,
    base64: b64
};
