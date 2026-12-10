#!/usr/bin/env python3
"""CubeBridge 发布包自检：任何机器上运行一次，确认包完整且可复现。

用法：python 验证包.py
不依赖第三方库，只读不写。全部通过打印「PASS」，任何一项失败打印「FAIL」并给出原因。
"""

import hashlib
import json
import pathlib
import re
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent
EXPECTED_SHA256 = "006d1bbf22a9ba5dcb820a0c1942e1c51bb3fe8a580b862ab596091a4c75bd7d"
EXPECTED_VERSION = "0.1.2"
EXPECTED_ENTRIES = {
    ".edaignore", "extension.json", "dist/index.js", "images/logo.png"
}

failures = []


def check(name, ok, detail=""):
    print(("  OK   " if ok else "  FAIL ") + name + (("  -> " + detail) if detail else ""))
    if not ok:
        failures.append(name)


print("CubeBridge 发布包自检")
print("=" * 50)

# 1. 安装包存在、校验和一致
pkg = ROOT / "cubebridge-minsys_v0.1.2.eext"
check("安装包存在", pkg.is_file(), str(pkg))
if pkg.is_file():
    actual = hashlib.sha256(pkg.read_bytes()).hexdigest()
    check("SHA256 与发布值一致", actual == EXPECTED_SHA256, actual)
    # 2. 包内条目干净，无 SDK 杂物
    try:
        with zipfile.ZipFile(pkg) as z:
            names = set(n for n in z.namelist() if not n.endswith("/"))
            check("包内只有 4 个必需文件", names == EXPECTED_ENTRIES, ", ".join(sorted(names)))
            check("无 SDK 多语言文档混入", not any("README." in n for n in names))
            # 3. extension.json 可解析、版本一致
            ext = json.loads(z.read("extension.json"))
            check("extension.json 可解析", True)
            check("版本号与文件名一致", ext.get("version") == EXPECTED_VERSION, str(ext.get("version")))
            check("三个菜单项齐全", len(ext.get("headerMenus", {}).get("sch", [{}])[0].get("menuItems", [])) == 3)
            check("入口文件存在", "dist/index.js" in names)
    except Exception as exc:
        check("包结构可读取", False, str(exc))

# 4. 文档齐全
for doc in ["CubeBridge扩展-安装与使用.md", "CubeBridge扩展-在嘉立创里的工作流程.html", "CubeMX设置优化提示-示例.html"]:
    check("文档 " + doc, (ROOT / "docs" / doc).is_file())

# 5. 样例 .ioc 可被解析层接受的关键字段
sample = ROOT / "samples" / "s1_minimal.ioc"
if sample.is_file():
    text = sample.read_text(encoding="utf-8")
    for key, val in [("File.Version", "6"), ("Mcu.Package", "LQFP48")]:
        m = re.search(r"^" + re.escape(key) + r"=(.+)$", text, re.M)
        check("样例 %s=%s" % (key, val), bool(m and m.group(1).strip() == val))
    check("样例含 STM32F103C 型号", "STM32F103C" in text)
else:
    check("样例 s1_minimal.ioc 存在", False)

print("=" * 50)
if failures:
    print("FAIL  (%d 项未通过): %s" % (len(failures), "; ".join(failures)))
    sys.exit(1)
print("PASS  包完整、版本一致、可复现")
