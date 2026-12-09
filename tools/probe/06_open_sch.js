/* 探针 06：切到目标工程 → 建原理图 → 开文档
 * 关键判据：openProject 返回 true 后 createSchematic 必须给出 UUID
 */
const projectUuid = __CLI__.args.projectUuid;
if (!projectUuid) throw new Error("缺 projectUuid 参数");

const opened = await eda.dmt_Project.openProject(projectUuid);
if (!opened) throw new Error("openProject 返回 false，工程打不开");

const ready = await eda.dmt_Project.waitForReady(projectUuid, 60000);

const current = await eda.dmt_Project.getCurrentProjectInfo();

const schematicUuid = await eda.dmt_Schematic.createSchematic();
if (!schematicUuid) throw new Error("createSchematic 仍返回空");

const schInfo = await eda.dmt_Schematic.getSchematicInfo(schematicUuid);
if (!schInfo || !schInfo.page || !schInfo.page.length) throw new Error("原理图无页面");

const pageUuid = schInfo.page[0].uuid;
const tabId = await eda.dmt_EditorControl.openDocument(pageUuid);
if (!tabId) throw new Error("openDocument 返回空");
const docReady = await eda.dmt_EditorControl.waitForDocumentReady(tabId);

return {
    opened: opened,
    ready: ready,
    currentProjectName: current && current.friendlyName,
    schematicUuid: schematicUuid,
    pageUuid: pageUuid,
    tabId: tabId,
    docReady: docReady
};
