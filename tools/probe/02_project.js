/* 探针 02：建工程 → 等就绪 → 建原理图 → 打开文档
 * 返回每一步的真实标识，任一环节失败就地抛错，不做静默降级
 */
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const stamp = Date.now();
const projectUuid = await eda.dmt_Project.createProject(
    "CubeBridge_探针 " + stamp,
    "cubebridge-probe-" + stamp,
    undefined,
    undefined,
    "CubeBridge 七连试探工程",
    undefined,
    "EPRJ3"
);
if (!projectUuid) throw new Error("createProject 返回空，工程创建失败");

const ready = await eda.dmt_Project.waitForReady();
if (!ready) throw new Error("waitForReady 超时，工程树未就绪");

await sleep(2000);
const info = await eda.dmt_Project.getProjectInfo(projectUuid);

const schematicUuid = await eda.dmt_Schematic.createSchematic();
if (!schematicUuid) throw new Error("createSchematic 返回空，原理图创建失败");

await eda.dmt_Project.waitForReady();
const schInfo = await eda.dmt_Schematic.getSchematicInfo(schematicUuid);

const tabId = await eda.dmt_EditorControl.openDocument(schInfo.page[0].uuid);
if (!tabId) throw new Error("openDocument 返回空，文档打不开");
const docReady = await eda.dmt_EditorControl.waitForDocumentReady(tabId);
if (!docReady) throw new Error("waitForDocumentReady 超时");

return {
    projectUuid: projectUuid,
    friendlyName: info && info.friendlyName,
    schematicUuid: schematicUuid,
    pageUuid: schInfo.page[0].uuid,
    tabId: tabId,
    docReady: docReady
};
