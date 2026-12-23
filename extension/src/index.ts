/**
 * CubeBridge —— 在嘉立创EDA专业版里把 STM32CubeMX 的 .ioc 变成最小系统原理图。
 *
 * 全部逻辑跑在 EDA 进程内（扩展上下文），通过 eda.* 接口直接落图元：
 *   菜单点击 → 选 .ioc → 解析校验 → 放器件 → 挂网络 → DRC → 导网表对账 → 弹结果
 * 不依赖任何外部程序，也不读写 EDA 工程文件。
 */

// @ts-nocheck

/* ------------------------------------------------------------------ *
 * 一、数据表：器件 C 号、版面坐标、网络清单
 * ------------------------------------------------------------------ */

/** 立创商城 C 号 + 器件名（名字取自 data/parts_f103c8t6.json 实测命中值），不符就报错 */
const PARTS = {
	mcu: { cnum: 'C8734', name: 'STM32F103C8T6' },
	res_10k: { cnum: 'C25804', name: '0603WAF1002T5E' },
	cap_100n: { cnum: 'C14663', name: 'CC0603KRX7R9BB104' },
	xtal_8m: { cnum: 'C12674', name: 'X49SM8MSD2SC' },
	cap_22p: { cnum: 'C140958', name: 'C0603C220J2GAC7867' },
};

/** MCU 摆放原点。A4 图框 (0,0)–(1170,825)，标题栏占右下角，绘图区约 x∈[60,1120] y∈[60,540] */
const MCU_AT = [500, 380];

/** 外围件：(器件键, x, y)。EDA 的 y 轴向上为正，y 越大越靠上 */
const LAYOUT = [
	['res_10k', 180, 140],
	['res_10k', 180, 260],
	['cap_100n', 180, 380],
	['cap_100n', 180, 500],
	['xtal_8m', 830, 520],
	['cap_22p', 830, 440],
	['cap_22p', 830, 360],
];

/** 外围件两端的网络：槽位 → [1 脚网络, 2 脚网络] */
const PERIPHERAL_NETS = {
	'res_10k@180,140': ['NRST', '3V3'],
	'res_10k@180,260': ['BOOT0', 'GND'],
	'cap_100n@180,380': ['3V3', 'GND'],
	'cap_100n@180,500': ['3V3', 'GND'],
	'xtal_8m@830,520': ['OSC_IN', 'OSC_OUT'],
	'cap_22p@830,440': ['OSC_IN', 'GND'],
	'cap_22p@830,360': ['OSC_OUT', 'GND'],
};

/** 最小系统固定要接的 MCU 引脚：引脚名 → 网络 */
const MCU_FIXED_NETS = [
	['VBAT', '3V3'],
	['VDD_1', '3V3'],
	['VDD_2', '3V3'],
	['VDD_3', '3V3'],
	['VSS_1', 'GND'],
	['VSS_2', 'GND'],
	['VSS_3', 'GND'],
	['NRST', 'NRST'],
	['BOOT0', 'BOOT0'],
	['PD0', 'OSC_IN'],
	['PD1', 'OSC_OUT'],
	['PA13', 'SWDIO'],
	['PA14', 'SWCLK'],
];

const STUB_LENGTH = 60; // 引脚外拉段长度（10mil 单位）
const STAGGER_STEP = 32; // 同边相邻引脚交错量
const POWER_PULL_RIGHT = 150; // 右侧电源/地标识专用外拉长度

/* ------------------------------------------------------------------ *
 * 二、.ioc 解析
 * ------------------------------------------------------------------ */

/**
 * 把 .ioc 当平面 INI 读：CubeMX 的格式是 `键=值`，同名键靠 `Mcu.Pin0/Pin1` 编号区分。
 * 这里不做 section 划分，直接收集所有键值，重复键放到数组里。
 */
function parseIoc(text) {
	const map = Object.create(null);
	for (const raw of String(text).split(/\r?\n/)) {
		const line = raw.trim();
		if (!line || line.charAt(0) === '#' || line.indexOf('=') < 0)
			continue;
		const idx = line.indexOf('=');
		const key = line.slice(0, idx).trim();
		const value = line.slice(idx + 1).trim();
		if (map[key] === undefined)
			map[key] = value;
		else if (Array.isArray(map[key]))
			map[key].push(value);
		else
			map[key] = [map[key], value];
	}
	return map;
}

function listValues(map, key) {
	const v = map[key];
	if (v === undefined)
		return [];
	return Array.isArray(v) ? v : [v];
}

/** 从 `Mcu.PinN=PA9` 这类条目还原“引脚 → 信号”表 */
function extractPins(map) {
	const pins = [];
	for (const k of Object.keys(map)) {
		if (!/^Mcu\.Pin\d+$/.test(k))
			continue;
		for (const pinName of listValues(map, k)) {
			const base = String(pinName).split('-')[0];
			pins.push({
				key: pinName,
				base,
				signal: String(map[`${pinName}.Signal`] || ''),
				label: String(map[`${pinName}.GPIO_Label`] || ''),
			});
		}
	}
	return pins;
}

/** 校验 .ioc：版本、芯片型号、封装、引脚计数，任何一项不符就抛错并说明原因 */
function validateIoc(map) {
	const version = String(map['File.Version'] || '');
	if (version !== '6')
		throw new Error(`只支持 CubeMX File.Version=6，这份是 ${version || '空'}`);
	const mcuName = String(map['Mcu.Name'] || '');
	// CubeMX 里同一个料可能写成 STM32F103C8Tx，也可能写成 STM32F103C(8-B)Tx（括号表示可替换封装选项），
	// 所以先去掉括号、空格和连字符再比前缀，两种写法都认。
	const normName = mcuName.replace(/[()\-\s]/g, '').toUpperCase();
	if (!/^STM32F103C8/.test(normName))
		throw new Error(`只支持 STM32F103C8Tx（含 STM32F103C(8-B)Tx 写法），这份是 ${mcuName || '空'}`);
	const pkg = String(map['Mcu.Package'] || '');
	if (pkg !== 'LQFP48')
		throw new Error(`只支持 LQFP48 的 C8T6，这份是 ${pkg || '空'}`);
	const declared = Number(map['Mcu.PinNb'] || 0);
	const actual = Object.keys(map).filter(k => /^Mcu\.Pin\d+$/.test(k)).length;
	if (declared && actual && declared !== actual)
		throw new Error(`Mcu.PinNb=${declared} 与实际 Pin 条目 ${actual} 条不一致，.ioc 可能被截断`);
	return { version, mcuName, pkg };
}

/* ------------------------------------------------------------------ *
 * 三、放器件 / 挂网络（全部走 sch_ 图元接口）
 * ------------------------------------------------------------------ */

async function findDevice(spec) {
	let res;
	try {
		res = await eda.lib_Device.search(spec.name, undefined, undefined, undefined, 20, 1);
	}
	catch (e) {
		throw new Error(`器件库搜索失败（EDA 处于“半离线”时库不可用，请切到联网后重试）：${e && e.message ? e.message : e}`);
	}
	// 官方返回 {count, lists, page, ...}；个别版本直接给数组，两种都兼容
	const hits = Array.isArray(res) ? res : (res && Array.isArray(res.lists) ? res.lists : []);
	if (!hits.length)
		throw new Error(`库里搜不到 ${spec.name}${res === undefined ? '（器件库无响应，EDA 可能处于半离线状态，请切联网）' : ''}`);
	const dev = hits.find(h => String(h.supplierId) === spec.cnum);
	if (!dev)
		throw new Error(`库里没有 C 号 ${spec.cnum}（搜 ${spec.name} 得 ${hits.length} 条）`);
	return dev;
}

async function readPins(pid) {
	const list = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(pid);
	const pins = [];
	for (const p of list) {
		pins.push({
			n: String(await p.pinNumber),
			name: String(await p.pinName),
			x: await p.x,
			y: await p.y,
			rot: await p.rotation,
		});
	}
	return pins;
}

async function place(key, x, y) {
	const dev = await findDevice(PARTS[key]);
	const comp = await eda.sch_PrimitiveComponent.create(dev, x, y);
	const pid = String(await comp.primitiveId);
	return { key, pid, pins: await readPins(pid), name: dev.name };
}

function kindOf(net) {
	if (net === '3V3')
		return 'power';
	if (net === 'GND')
		return 'ground';
	return 'port';
}

/**
 * 从引脚往外拉一段线，末端挂标识/端口。
 * 三种类型的画法差异是踩出来的：电源/地标识自带文字，再给导线命名就会叠两层字；
 * 普通端口反过来，不命名就一个字都不显示。
 */
async function attachNet(pid, pinNo, net, len) {
	const pins = await readPins(pid);
	const pin = pins.find(p => p.n === String(pinNo));
	if (!pin)
		throw new Error(`器件 ${pid} 上找不到 ${pinNo} 脚`);
	const kind = kindOf(net);
	const dir = pin.rot === 180 ? [-1, 0] : pin.rot === 0 ? [1, 0] : pin.rot === 90 ? [0, 1] : [0, -1];
	const sx = pin.x + dir[0] * len;
	const sy = pin.y + dir[1] * len;
	const flagRot = pin.rot === 180 ? 180 : 0;

	await eda.sch_PrimitiveWire.create([[pin.x, pin.y, sx, sy]], kind === 'port' ? net : undefined);
	if (kind === 'power')
		await eda.sch_PrimitiveComponent.createNetFlag('Power', net, sx, sy, flagRot, false);
	else if (kind === 'ground')
		await eda.sch_PrimitiveComponent.createNetFlag('Ground', net, sx, sy, flagRot, false);
	else
		await eda.sch_PrimitiveComponent.createNetPort('BI', net, sx, sy, pin.rot, false);
}

/* ------------------------------------------------------------------ *
 * 四、主流程
 * ------------------------------------------------------------------ */

/** 当前打开的原理图页；没有就先建一张 */
async function ensureSchematicPage() {
	try {
		const page = await eda.dmt_Schematic.getCurrentSchematicPageInfo();
		if (page && (page.uuid || page.pageUuid))
			return page;
	}
	catch { /* 没有当前页，往下建 */ }

	const sch = await eda.dmt_Schematic.createSchematic();
	if (!sch)
		throw new Error('建不出原理图（工程没打开？）');
	const info = await eda.dmt_Schematic.getSchematicInfo(sch);
	if (!info || !info.page || !info.page.length)
		throw new Error('新建的原理图没有页面');
	const tab = await eda.dmt_EditorControl.openDocument(info.page[0].uuid);
	await eda.dmt_EditorControl.waitForDocumentReady(tab);
	return info.page[0];
}

/** 把 PADS 网表整理成 {网络名: 脚数}，用来和“我挂了多少脚”对账 */
function countNetlist(text) {
	const counts = {};
	let cur = null;
	for (const ln of String(text).split(/\r?\n/)) {
		if (/^\*SIGNAL\*\s+/.test(ln)) {
			cur = ln.replace(/^\*SIGNAL\*\s+/, '').trim();
			counts[cur] = 0;
		}
		else if (cur && ln.trim() && ln.charAt(0) !== '*') {
			counts[cur] += ln.trim().split(/\s+/).length;
		}
	}
	return counts;
}

/**
 * 生成最小系统。返回“生成事实”，由调用方决定怎么展示。
 * expected 是本次主动挂上去的脚数，拿来和 PADS 网表逐个网络核对。
 */
async function buildMinimalSystem(iocPins) {
	await ensureSchematicPage();

	const expected = {};
	const bump = (net) => { expected[net] = (expected[net] || 0) + 1; };

	// 1) MCU
	const mcu = await place('mcu', MCU_AT[0], MCU_AT[1]);

	// 2) 要接的网络：固定最小系统 + .ioc 里配置过的信号引脚
	const targets = [];
	for (const [pinName, net] of MCU_FIXED_NETS) {
		const pin = mcu.pins.find(p => p.name.split('-')[0] === pinName || p.name === pinName);
		if (!pin)
			throw new Error(`符号上找不到引脚 ${pinName}`);
		targets.push({ pinNo: pin.n, pinName, net });
	}
	const covered = new Set(MCU_FIXED_NETS.map(t => t[0]));
	const extra = [];
	for (const p of iocPins) {
		if (covered.has(p.base) || !p.signal)
			continue;
		if (/^GPIO_/.test(p.signal) && !p.label)
			continue; // 没起名字的普通 GPIO 不引出来
		const net = /^GPIO_/.test(p.signal) ? p.label : p.signal;
		if (!net)
			continue;
		const pin = mcu.pins.find(q => q.name.split('-')[0] === p.base || q.name === p.base);
		if (!pin)
			continue; // .ioc 里的脚不在这个符号上，跳过
		targets.push({ pinNo: pin.n, pinName: p.base, net });
		extra.push(`${p.base} → ${net}`);
	}

	// 3) 同边相邻引脚交错外拉，避免两行标签文字叠在一起
	const stagger = {};
	const bySide = {};
	for (const t of targets) {
		const pin = mcu.pins.find(p => p.n === t.pinNo);
		(bySide[String(pin.rot)] = bySide[String(pin.rot)] || []).push(pin);
	}
	for (const side of Object.keys(bySide)) {
		bySide[side].sort((a, b) => b.y - a.y).forEach((pin, i) => {
			stagger[pin.n] = STUB_LENGTH + STAGGER_STEP * (i % 2);
		});
	}
	// 右侧电源/地再往外推一列，避开下面几行的 SWD 端口文字
	for (const t of targets) {
		if (kindOf(t.net) === 'port')
			continue;
		const pin = mcu.pins.find(p => p.n === t.pinNo);
		if (pin.x > MCU_AT[0])
			stagger[t.pinNo] = POWER_PULL_RIGHT;
	}

	for (const t of targets) {
		await attachNet(mcu.pid, t.pinNo, t.net, stagger[t.pinNo]);
		bump(t.net);
	}

	// 4) 外围件
	for (const [key, x, y] of LAYOUT) {
		const comp = await place(key, x, y);
		const nets = PERIPHERAL_NETS[`${key}@${x},${y}`] || [];
		for (let i = 0; i < nets.length; i++) {
			await attachNet(comp.pid, String(i + 1), nets[i], STUB_LENGTH);
			bump(nets[i]);
		}
	}

	// 5) 自检：ERC + PADS 网表对账
	await eda.sch_Document.waitForAllDocsConsistent();
	const drcRaw = await eda.sch_Drc.check(true, false, true);
	const drc = Array.isArray(drcRaw) ? drcRaw : [drcRaw];
	const drcCount = {};
	for (const v of drc) {
		const t = (v && v.type) || 'unknown';
		drcCount[t] = (drcCount[t] || 0) + 1;
	}

	const actual = countNetlist((await eda.sch_Netlist.getNetlist('PADS')) || '');

	const mismatch = [];
	for (const net of Object.keys(expected)) {
		const want = expected[net];
		const got = actual[net];
		if (got === undefined)
			mismatch.push(`${net}：期望 ${want} 脚，网表里没有`);
		else if (got !== want)
			mismatch.push(`${net}：期望 ${want} 脚，网表 ${got} 脚`);
	}

	return {
		devices: 1 + LAYOUT.length,
		nets: Object.keys(expected).length,
		expected,
		actual,
		mismatch,
		drcCount,
		drcTotal: drc.length,
		extraSignals: extra,
		extraCount: extra.length,
	};
}

/* ------------------------------------------------------------------ *
 * 五、菜单入口
 * ------------------------------------------------------------------ */

function report(result, source, pcb) {
	const lines = [`来源：${source}`, `原理图：器件 ${result.devices} 个，网络 ${result.nets} 个（其中 .ioc 信号 ${result.extraCount} 个）`, '', '网络对账（工具挂的脚数 vs PADS 网表）：'];
	const nets = Object.keys(result.expected).sort();
	let row = '';
	nets.forEach((net, i) => {
		const want = result.expected[net];
		const got = result.actual[net];
		const ok = got === want ? '√' : '×';
		const note = got === undefined ? '（网表无）' : (got !== want ? `（网表 ${got}）` : '');
		row += `${ok} ${net} ${want}${note}`;
		row += i % 3 === 2 ? '\n' : '    ';
	});
	lines.push(row.trim());
	lines.push('');
	lines.push(result.mismatch.length ? `对账：${result.mismatch.length} 处不一致` : '对账：全部一致');
	lines.push(`DRC：${result.drcTotal} 条 ${JSON.stringify(result.drcCount)}`);
	if (result.extraSignals.length)
		lines.push(`.ioc 额外信号：${result.extraSignals.join('、')}`);
	if (pcb) {
		lines.push('', `PCB（${pcb.layerCount} 层铜${pcb.planes ? `，Inner1 GND / Inner2 3V3 内电层 ${pcb.planes} 个` : ''}）：`);
		lines.push(`板框 1 个，导入器件 ${pcb.components} 个，走线 ${pcb.tracks} 段，过孔 ${pcb.vias} 个，剩余飞线 ${pcb.ratlines} 条`);
		lines.push(`自动布局：${pcb.layoutOk ? '完成' : '跳过'}；自动布线：${pcb.routed}/${pcb.totalNets} 网络`);
		lines.push(`PCB DRC：${pcb.drcState === 'passed' ? '通过' : '未通过'}（${pcb.drcCount} 条违规）`);
		if (pcb.layerErr || pcb.pourErr)
			lines.push(`层配置提示：${pcb.layerErr || ''} ${pcb.pourErr || ''}`.trim());
	}
	eda.sys_Dialog.showInformationMessage(lines.join('\n'), 'CubeBridge 生成完成（原理图 + PCB）');
}

/**
 * 把当前原理图变更导入 PCB，生成板框、自动布局、自动布线、跑 PCB DRC 并保存。
 * 全部走 EDA 官方 eda.* 接口，跑在扩展上下文内，不借助外部程序。
 */
async function buildPcbStage() {
	try { await eda.sch_Document.save(); } catch (_e) { /* 保存失败不阻断导入 */ }
	const page = await eda.dmt_Schematic.getCurrentSchematicPageInfo();
	if (!page || !page.uuid)
		throw new Error('拿不到当前原理图页 UUID');

	let pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
	if (!pcbs || !pcbs.length) {
		const created = await eda.dmt_Pcb.createPcb('PCB1');
		if (!created)
			throw new Error('创建 PCB 失败');
		try { await eda.dmt_Project.waitForReady(); } catch (_e) { /* 忽略等待失败 */ }
		pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
	}
	if (!pcbs || !pcbs.length)
		throw new Error('工程内没有可用 PCB');

	const pcbUuid = pcbs[0].uuid;
	const tab = await eda.dmt_EditorControl.openDocument(pcbUuid);
	await eda.dmt_EditorControl.waitForDocumentReady(tab);
	const imported = await eda.pcb_Document.importChanges(page.uuid, true);
	if (!imported)
		throw new Error('原理图变更导入 PCB 失败');

	const comps = await eda.pcb_PrimitiveComponent.getAll();
	let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
	for (const c of comps || []) {
		if (typeof c.x === 'number') { minX = Math.min(minX, c.x); maxX = Math.max(maxX, c.x); }
		if (typeof c.y === 'number') { minY = Math.min(minY, c.y); maxY = Math.max(maxY, c.y); }
	}
	if (!isFinite(minX)) throw new Error('PCB 内没有可用器件，无法生成板框');

	// 闭合板框必须用 Polyline 画在 BOARD_OUTLINE(11) 层，留 300 mil 余量
	const margin = 300;
	const x1 = minX - margin, y1 = minY - margin;
	const x2 = maxX + margin, y2 = maxY + margin;
	for (const o of (await eda.pcb_PrimitivePolyline.getAll()) || []) {
		if (o.getState_Layer && o.getState_Layer() === 11)
			await eda.pcb_PrimitivePolyline.delete(o.getState_PrimitiveId());
	}
	const poly = eda.pcb_MathPolygon.createPolygon([x1, y1, 'L', x2, y1, x2, y2, x1, y2, x1, y1]);
	if (!poly) throw new Error('板框多边形构造失败');
	await eda.pcb_PrimitivePolyline.create('', 11, poly, 5, false);

	let layoutOk = false;
	try {
		const lr = await eda.pcb_Document.autoLayout();
		layoutOk = !!(lr && lr.success);
	} catch (_e) { /* 布局失败不阻断布线 */ }
	// 布局后器件位置会变，重算板框包住最终位置
	const placed = await eda.pcb_PrimitiveComponent.getAll();
	minX = Infinity; maxX = -Infinity; minY = Infinity; maxY = -Infinity;
	for (const c of placed || []) {
		if (typeof c.x === 'number') { minX = Math.min(minX, c.x); maxX = Math.max(maxX, c.x); }
		if (typeof c.y === 'number') { minY = Math.min(minY, c.y); maxY = Math.max(maxY, c.y); }
	}
	const fx1 = minX - margin, fy1 = minY - margin, fx2 = maxX + margin, fy2 = maxY + margin;
	for (const o of (await eda.pcb_PrimitivePolyline.getAll()) || []) {
		if (o.getState_Layer && o.getState_Layer() === 11)
			await eda.pcb_PrimitivePolyline.delete(o.getState_PrimitiveId());
	}
	const finalPoly = eda.pcb_MathPolygon.createPolygon([fx1, fy1, 'L', fx2, fy1, fx2, fy2, fx1, fy2, fx1, fy1]);
	await eda.pcb_PrimitivePolyline.create('', 11, finalPoly, 5, false);

	// 4 层板：Top(1) / Inner1(15, GND 平面) / Inner2(16, 3V3 平面) / Bottom(2)
	// 必须在 importChanges + 自动布局 + 板框全部完成后再设层数：提前设置会被文档刷新复位
	let layerCount = 2;
	let layerErr = '';
	try {
		if (eda.pcb_Layer && typeof eda.pcb_Layer.setTheNumberOfCopperLayers === 'function') {
			const ok = await eda.pcb_Layer.setTheNumberOfCopperLayers(4);
			layerCount = await eda.pcb_Layer.getTheNumberOfCopperLayers();
			if (!ok || layerCount < 4) layerErr = `set4=${ok}, count=${layerCount}`;
		}
	} catch (_e) { layerErr = String(_e); layerCount = 2; }
	const routeLayers = layerCount >= 4 ? [1, 15, 16, 2] : [1, 2];
	// 用 existingPrimitiveMode:'remove' 让引擎先清旧铜再重布；实测比先 clearRouting 再空板布线快一个量级
	const routing = await eda.pcb_Document.autoRouting({
		optimization: 1,
		cornerStyle: 0,
		existingPrimitiveMode: 'remove',
		layers: routeLayers,
	});

	// 内电层：Inner1 = GND 平面，Inner2 = 3V3 平面（实心铺铜，内缩 20 mil 避开板框）
	let planes = 0;
	let pourErr = '';
	if (layerCount >= 4 && eda.pcb_PrimitivePour) {
		try {
			for (const old of (await eda.pcb_PrimitivePour.getAll()) || [])
				await eda.pcb_PrimitivePour.delete(old.getState_PrimitiveId());
			const inset = margin - 20;
			const px1 = fx1 + inset, py1 = fy1 + inset, px2 = fx2 - inset, py2 = fy2 - inset;
			for (const spec of [{ net: 'GND', layer: 15, name: 'GND_PLANE' }, { net: '3V3', layer: 16, name: '3V3_PLANE' }]) {
				try {
					const planePoly = eda.pcb_MathPolygon.createPolygon([px1, py1, 'L', px2, py1, px2, py2, px1, py2, px1, py1]);
					const p = await eda.pcb_PrimitivePour.create(spec.net, spec.layer, planePoly, 'solid', false, spec.name, 0, 10, false);
					if (p && spec.layer === 15 && p.setState_PreserveSilos) {
						p.setState_PreserveSilos(true);
						if (p.done) await p.done();
					}
					if (p) planes++;
				} catch (_e) { if (!pourErr) pourErr = spec.layer + ':' + String(_e); }
			}
			// GND 平面需要至少一个 GND 过孔锚定，否则填充孤岛会被 DRC 判 No Connection
			const gndVias = ((await eda.pcb_PrimitiveVia.getAll()) || []).filter(function (v) { return v.getState_Net && v.getState_Net() === 'GND'; });
			if (!gndVias.length && eda.pcb_PrimitiveVia) {
				const gndTracks = ((await eda.pcb_PrimitiveLine.getAll()) || []).filter(function (l) {
					return l.getState_Net && l.getState_Net() === 'GND' && l.getState_Layer() === 1;
				});
				if (gndTracks.length) {
					const t = gndTracks[0];
					const vx = (t.getState_StartX() + t.getState_EndX()) / 2;
					const vy = (t.getState_StartY() + t.getState_EndY()) / 2;
					try { await eda.pcb_PrimitiveVia.create('GND', vx, vy, 12, 24, 0, null, null, false); } catch (_e) { /* 锚点失败不阻断 */ }
				}
			}
			await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
		} catch (_e) { /* 平面铺铜失败不影响布线结果 */ }
	}
	await eda.pcb_Drc.check();
	const drc = await eda.pcb_Drc.getDrcResult();
	const rats = await eda.pcb_Document.getRatlines();
	const tracks = await eda.pcb_PrimitiveLine.getAll();
	const vias = eda.pcb_PrimitiveVia ? await eda.pcb_PrimitiveVia.getAll() : [];
	await eda.pcb_Document.save();
	try { await eda.pcb_Document.zoomToBoardOutline(); } catch (_e) { /* 缩放失败不影响结果 */ }
	return {
		components: (placed || []).length,
		layerCount,
		planes,
		layerErr,
		pourErr,
		layoutOk,
		routed: routing && routing.successNetsCount,
		totalNets: routing && routing.totalNetsCount,
		ratlines: rats && typeof rats.total === 'number' ? rats.total : (Array.isArray(rats) ? rats.length : 0),
		tracks: (tracks || []).length,
		vias: (vias || []).length,
		drcState: drc && drc.state,
		drcCount: drc && drc.totalCount,
	};
}

async function runFromText(text, source) {
	if (typeof text !== 'string' || !text.length)
		throw new Error('文件内容为空或不是文本（.ioc 应为纯文本 INI）');
	const map = parseIoc(text);
	const meta = validateIoc(map);
	const result = await buildMinimalSystem(extractPins(map));
	const pcb = await buildPcbStage();
	report(result, `${source}（ioc v${meta.version}）`, pcb);
}

/**
 * 把 EDA 返回的 File 对象读成文本。
 * 实测 EDA 的 File 包装不保证实现标准 Blob.text()，所以要按 text → arrayBuffer → FileReader 依次兜底。
 */
async function readFileText(file) {
	if (!file)
		throw new Error('没有拿到文件对象');
	if (typeof file.text === 'function') {
		try {
			const s = await file.text();
			if (typeof s === 'string' && s.length)
				return s;
		}
		catch (_e) { /* 落到下面的兜底 */ }
	}
	if (typeof file.arrayBuffer === 'function') {
		try {
			const buf = await file.arrayBuffer();
			if (buf)
				return new TextDecoder('utf-8').decode(buf);
		}
		catch (_e) { /* 落到下面的兜底 */ }
	}
	if (typeof FileReader !== 'undefined') {
		return await new Promise((resolve, reject) => {
			const r = new FileReader();
			r.onload = () => resolve(String(r.result || ''));
			r.onerror = () => reject(new Error('FileReader 读取失败'));
			r.readAsText(file, 'utf-8');
		});
	}
	const keys = Object.keys(file).join(',') || '空对象';
	throw new Error(`File 对象没有可读文本的方法（实际字段：${keys}）`);
}

export async function generateFromIoc() {
	try {
		const picked = await eda.sys_FileSystem.openReadFileDialog('.ioc');
		const file = Array.isArray(picked) ? picked[0] : picked;
		if (!file)
			return; // 用户取消
		eda.sys_ToastMessage.showMessage(`正在解析 ${file.name || '文件'}…`, 'info');
		await runFromText(await readFileText(file), file.name || '已选 .ioc');
	}
	catch (e) {
		const msg = e && e.message ? e.message : String(e);
		const stack = e && e.stack ? String(e.stack).split('\n').slice(0, 4).join(' | ') : '';
		eda.sys_Dialog.showInformationMessage(`生成失败：${msg}${stack ? '\n调用栈：' + stack : ''}`, 'CubeBridge');
	}
}

/** 不做文件对话框，直接给绝对路径 —— 方便复现同一份 .ioc（需要扩展的“外部交互”权限） */
export function generateFromPath() {
	eda.sys_Dialog.showInputDialog(
		'.ioc 文件的绝对路径',
		'例如 C:\\CubeBridge\\samples\\minimal-F103C8.ioc',
		'CubeBridge · 按路径生成',
		'text',
		'',
		{},
		async (value) => {
			if (!value)
				return;
			try {
				const file = await eda.sys_FileSystem.readFileFromFileSystem(String(value));
				if (!file)
					throw new Error('当前 EDA 版本的按路径读文件接口未返回内容，请改用「从 .ioc 生成最小系统…」选择文件');
				await runFromText(await readFileText(file), file.name || value);
			}
			catch (e) {
				eda.sys_Dialog.showInformationMessage(`生成失败：${e && e.message ? e.message : e}`, 'CubeBridge');
			}
		},
	);
}

export function about() {
	eda.sys_Dialog.showInformationMessage(
		[
			'CubeBridge 0.1.8',
			'把 STM32CubeMX 的 .ioc 直接变成嘉立创EDA里的最小系统原理图 + 4 层 PCB。',
			'支持：STM32F103C8T6 / LQFP48 / CubeMX v6 的 .ioc',
			'',
			'原理图：生成 8 个器件、13 个固定网络，引出 .ioc 配置信号，跑 DRC 与 PADS 网表对账；',
			'PCB：4 层板（Top / Inner1 GND 平面 / Inner2 3V3 平面 / Bottom）→ 板框 → 自动布局 → 4 层布线 → 内电层铺铜 → PCB DRC → 保存。',
		].join('\n'),
		'关于 CubeBridge',
	);
}

export function activate() { /* 菜单由 extension.json 注册，无需动态创建 */ }
