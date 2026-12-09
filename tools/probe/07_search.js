/* 探针 07：按关键字搜器件库，看返回结构里有没有 C 号（立创编号）
 * 半离线模式下器件库可能要联网，这里如实把失败原因带回去
 */
const key = (__CLI__.args && __CLI__.args.key) || "STM32F103C8T6";

let items = [];
let error = null;
try {
    items = await eda.lib_Device.search(key, undefined, undefined, undefined, 10, 1);
} catch (e) {
    error = String((e && e.message) || e);
}

const picked = (items || []).slice(0, 5).map((it) => {
    const shallow = {};
    for (const k of Object.keys(it)) {
        const v = it[k];
        if (v === null || ["string", "number", "boolean"].includes(typeof v)) shallow[k] = v;
    }
    return shallow;
});

return {
    keyword: key,
    error: error,
    total: (items || []).length,
    sampleKeys: (items && items[0]) ? Object.keys(items[0]) : [],
    items: picked
};
