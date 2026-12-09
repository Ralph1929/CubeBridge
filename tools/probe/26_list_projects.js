// 探针 26：列出本机全部工程的 uuid 与友好名，用于对上号
const uuids = await eda.dmt_Project.getAllProjectsUuid();
const out = [];
for (const u of uuids || []) {
    try {
        const info = await eda.dmt_Project.getProjectInfo(u);
        out.push({
            uuid: u,
            friendly: info && (info.friendlyName || info.name),
            path: info && info.path,
            format: info && (info.fileFormat || info.format)
        });
    } catch (e) {
        out.push({ uuid: u, error: String(e) });
    }
}
return { count: out.length, projects: out };
