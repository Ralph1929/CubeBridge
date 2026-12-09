/* 探针 04：以 eprj3 文本工程格式建工程，确认落盘形态 */
const stamp = Date.now();
const projectUuid = await eda.dmt_Project.createProject(
    "CubeBridge_E2E " + stamp,
    "cubebridge-e2e-" + stamp,
    undefined,
    undefined,
    "CubeBridge 七连试探：eprj3 文本工程",
    undefined,
    "eprj3"
);
if (!projectUuid) throw new Error("createProject 返回空");

const info = await eda.dmt_Project.getProjectInfo(projectUuid);
return { projectUuid: projectUuid, friendlyName: info && info.friendlyName, name: info && info.name, path: info && info.path };
