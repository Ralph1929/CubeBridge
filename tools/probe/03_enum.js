/* 探针 03：确认枚举命名空间是否可用，为 fileFormat 传对值做准备 */
const out = {
    hasFormatNs: typeof eda.EDMT_ProjectFileFormat,
    eprj3: eda.EDMT_ProjectFileFormat ? eda.EDMT_ProjectFileFormat.EPRJ3 : null,
    eprj2: eda.EDMT_ProjectFileFormat ? eda.EDMT_ProjectFileFormat.EPRJ2 : null,
    keys: eda.EDMT_ProjectFileFormat ? Object.keys(eda.EDMT_ProjectFileFormat) : []
};
return out;
