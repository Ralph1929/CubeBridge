/* 探针 01：确认 invoke 通道能读到 eda 命名空间，并列出关键 API 是否存在 */
const want = [
    "dmt_Project.createProject",
    "dmt_Project.getProjectInfo",
    "dmt_Schematic.createSchematic",
    "dmt_Board.createBoard",
    "lib_Device.search",
    "sch_PrimitiveComponent.create",
    "sch_PrimitiveWire.create",
    "sch_Drc.check",
    "sch_Netlist.getNetlist",
    "sch_ManufactureData.getNetlistFile"
];

const namespaceMap = {
    dmt_Project: "dmt_Project",
    dmt_Schematic: "dmt_Schematic",
    dmt_Board: "dmt_Board",
    lib_Device: "lib_Device",
    sch_PrimitiveComponent: "sch_PrimitiveComponent",
    sch_PrimitiveWire: "sch_PrimitiveWire",
    sch_Drc: "sch_Drc",
    sch_Netlist: "sch_Netlist",
    sch_ManufactureData: "sch_ManufactureData"
};

const result = {};
for (const item of want) {
    const [ns, fn] = item.split(".");
    const holder = eda[namespaceMap[ns]];
    result[item] = holder ? typeof holder[fn] : "NO_NAMESPACE";
}
return result;
