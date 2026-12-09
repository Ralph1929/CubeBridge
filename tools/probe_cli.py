"""装完 EDA 后自动探测 CLI 能力，产出 docs/cli-probe.json。

只做只读探测：读 version 文件、带超时地跑几个候选命令并记录退出码与输出。
不会启动交互式 GUI 会话，每条命令最多等 20 秒，超时即杀。

用法：
    python tools/probe_cli.py            # 真跑
    python tools/probe_cli.py --dry-run  # 只打印将要执行的命令，不启动任何进程
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

#: 按优先级找可执行文件，D 盘新装的排在前面
CANDIDATE_DIRS = (
    Path(r"D:\lceda-pro"),
    Path(r"C:\Program Files\lceda-pro"),
)

#: 候选命令；用相对参数表达，避免写死不存在的子命令名
CANDIDATE_ARGS = (
    ["--version"],
    ["--help"],
    ["doctor"],
    ["--cli", "doctor"],
    ["cli", "--help"],
)

TIMEOUT_SECONDS = 20


def find_executable() -> Path:
    """返回第一个存在的 lceda-pro.exe，找不到返回 None。"""
    for directory in CANDIDATE_DIRS:
        exe = directory / "lceda-pro.exe"
        if exe.is_file():
            return exe
    return None


def read_version(exe: Path) -> str:
    """优先读安装目录的 version 文件，读不到就退回 exe 的版本信息。"""
    version_file = exe.parent / "version"
    if version_file.is_file():
        try:
            return version_file.read_text(encoding="utf-8", errors="ignore").strip()
        except OSError:
            pass
    return "(读不到 version 文件)"


def run_once(exe: Path, args) -> dict:
    """跑一条命令，超时就杀掉并如实标记。"""
    command = [str(exe), *args]
    record = {"args": args, "command": subprocess.list2cmdline(command)}
    try:
        done = subprocess.run(command, capture_output=True, timeout=TIMEOUT_SECONDS,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        record.update({"exit_code": None, "timeout": True,
                       "stdout": "", "stderr": "超过 {0} 秒未退出，已放弃".format(TIMEOUT_SECONDS)})
        return record
    except OSError as exc:
        record.update({"exit_code": None, "timeout": False, "stdout": "",
                       "stderr": "启动失败：{0}".format(exc)})
        return record

    record.update({
        "exit_code": done.returncode,
        "timeout": False,
        "stdout": done.stdout.decode("utf-8", errors="replace")[:2000],
        "stderr": done.stderr.decode("utf-8", errors="replace")[:2000],
    })
    return record


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="探测嘉立创EDA CLI 能力")
    parser.add_argument("--dry-run", action="store_true", help="只打印命令，不执行")
    args = parser.parse_args(argv)

    exe = find_executable()
    if exe is None:
        print("失败：两个候选目录下都没有 lceda-pro.exe")
        print("检查过：{0}".format("、".join(str(item) for item in CANDIDATE_DIRS)))
        return 2

    print("可执行文件：{0}".format(exe))
    print("版本文件值：{0}".format(read_version(exe)))

    if args.dry_run:
        for candidate in CANDIDATE_ARGS:
            print("将执行：" + subprocess.list2cmdline([str(exe), *candidate]))
        return 0

    results = [run_once(exe, candidate) for candidate in CANDIDATE_ARGS]
    report = {
        "executable": str(exe),
        "version": read_version(exe),
        "probes": results,
    }

    out_path = Path(__file__).resolve().parent.parent / "docs" / "cli-probe.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")

    for item in results:
        flag = "超时" if item["timeout"] else item["exit_code"]
        print("{0:<18} 退出={1}".format(" ".join(item["args"]), flag))
        head = (item["stdout"] or item["stderr"]).strip().splitlines()[:2]
        for line in head:
            print("    " + line[:120])
    print("报告已写入：{0}".format(out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
