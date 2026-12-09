/* 探针 05：在 eprj3 工程上建原理图并打开文档
 * 工程树就绪与否如实返回，不因等待失败就中断——建图与开文档才是本步的判据
 */
const projectUuid = __CLI__.args.projectUuid;
if (!projectUuid) throw new Error("缺 projectUuid 参数");

const ready = await eda.dmt_Project.waitForReady(projectUuid, 30000);

const schematicUuid = await eda.dmt_Schematic.createSchematic();
if (!schematicUuid) throw new Error("createSchematic 返回空，原理图创建失败");

const schInfo = await eda.dmt_Schematic.getSchematicInfo(schematicUuid);
if (!schInfo || !schInfo.page || !schInfo.page.length) {
    throw new Error("原理图无页面，后续连线与 ERC 无从谈起");
}

const pageUuid = schInfo.page[0].uuid;
const tabId = await eda.dmt_EditorControl.openDocument(pageUuid);
if (!tabId) throw new Error("openDocument 返回空");
const docReady = await eda.dmt_EditorControl.waitForDocumentReady(tabId);

return {
    ready: ready,
    schematicUuid: schematicUuid,
    pageCount: schInfo.page.length,
    pageUuid: pageUuid,
    tabId: tabId,
    docReady: docReady
};
