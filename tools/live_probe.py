# -*- coding: utf-8 -*-
"""探测 GUI 窗口会话：器件库搜索 + 图元清空接口 + 当前元件。

用法：
    先 `lceda-pro.exe session list` 找到 headless:false 的窗口会话 ID，然后
    python tools/live_probe.py <会话ID>
    或设环境变量 LCEDA_SID 后直接运行。
    不传时回退到 2026-12-11 那次演示的窗口 ID（仅供留档，通常已失效）。
"""
import os
import sys

from cubebridge.eda_cli import EdaCli

SID = (sys.argv[1] if len(sys.argv) > 1 else
       os.environ.get("LCEDA_SID") or
       "5e2484a4-d1e5-45bb-b6f9-7f3e0e3282cd")

e = EdaCli()
e.session_id = SID
e._owned_session = False

CODE = r"""
var out = {};
// 1. 器件库搜索能否返回
try {
  var hits = await eda.lib_Device.search("STM32F103C8T6", undefined, undefined, undefined, 20, 1);
  out.searchType = Array.isArray(hits) ? "array" : typeof hits;
  out.searchLen = hits && hits.length ? hits.length : 0;
  if (hits && hits.length) {
    var h = hits.find(function (x) { return String(x.supplierId) === "C8734"; }) || hits[0];
    out.first = { name: h.name, cnum: String(h.supplierId), fp: h.footprintName };
  }
} catch (err) { out.searchErr = String(err); }
// 2. 删除/清空接口
var api = ["delete", "remove", "clear", "deleteAll", "removeAll", "getAll"];
out.compApi = {};
for (var i = 0; i < api.length; i++) {
  try { out.compApi[api[i]] = typeof eda.sch_PrimitiveComponent[api[i]]; } catch (err) {}
}
// 3. 当前元件
try {
  var comps = await eda.sch_PrimitiveComponent.getAll();
  out.comps = [];
  if (comps) for (var j = 0; j < comps.length; j++) {
    out.comps.push({ name: await comps[j].name, pid: String(await comps[j].primitiveId) });
  }
} catch (err) { out.compsErr = String(err); }
return out;
"""

print("PROBE", e.invoke(CODE))
