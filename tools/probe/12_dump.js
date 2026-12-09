/* 探针 12：把器件图元对象的真实字段摊开看 */
const raw = await eda.sch_PrimitiveComponent.getAll();
const rawList = Array.isArray(raw) ? raw : await raw.getAll();

const dump = async (c) => {
    const out = { keys: Object.keys(c) };
    for (const k of Object.keys(c)) {
        try {
            const v = c[k];
            const val = await v;
            if (val === null || ["string", "number", "boolean"].includes(typeof val)) out[k] = val;
            else out[k] = "[" + typeof val + "]";
        } catch (e) {
            out[k] = "ERR";
        }
    }
    return out;
};

const first = rawList.length ? await dump(rawList[0]) : null;
const ids = [];
for (const c of rawList) ids.push(await c.primitiveId);

return { count: rawList.length, ids: ids, first: first };
