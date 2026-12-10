"""EDA 命令行桥：把 `lceda-pro.exe` 的命令行能力包成可调用的 Python 接口。

为什么要有这一层：CLI 的 `invoke` 只接受一段 JS 源码，返回的是 JSON 信封，
错误码藏在 `ok` 字段里。业务代码不该直接拼命令行、也不该自己判 `ok`。
这一层只做三件事：起进程、取 JSON、把 `ok:false` 变成异常。

对外接口：
    EdaCli.detect() -> Path             # 找本机 lceda-pro.exe
    EdaCli.ensure_session() -> str      # 开（或复用）一个无窗口会话
    EdaCli.invoke(code, args=None)      # 跑一段 JS，返回 value
    EdaCli.stop()                       # 关掉本进程起的服务
"""

import json
import os
import subprocess
import tempfile
from pathlib import Path

from .errors import EdaCliError

#: 跨机器可用的探测来源。顺序：环境变量 > PATH > 常见安装位置。
#: 不写死任何一台机器的盘符——赛事要求作品在别人机器上也能按说明复现。
ENV_EXE_VAR = "LCEDA_PRO_EXE"
DEFAULT_EXE_CANDIDATES = (
    Path("C:/Program Files/lceda-pro/lceda-pro.exe"),
    Path("C:/Program Files (x86)/lceda-pro/lceda-pro.exe"),
    Path("C:/Program Files/easyeda-pro/easyeda-pro.exe"),
    Path("C:/Program Files/EasyEDA Pro/easyeda-pro.exe"),
)

#: CLI 能力要求客户端 >= 4.1.70（赛事要求与官方 CLI 文档一致）
MIN_CLI_VERSION = (4, 1, 70)

#: 命令行里那行 NODE_OPTIONS 警告是 electron 打包版固定输出的噪音，不算错误
NOISE_MARKERS = ("NODE_OPTION", "ERROR:electron")


def _extract_json(text):
    """从命令输出里抠出 JSON 信封。

    lceda-pro 的 stdout 前面常有一行 electron 的 NODE_OPTIONS 警告，
    所以不能整段 json.loads，要定位第一个 '{' 再解析。
    """
    if not text:
        raise EdaCliError("命令没有任何输出")
    start = text.find("{")
    if start < 0:
        raise EdaCliError("输出里找不到 JSON：{0}".format(text[:200]))
    try:
        return json.loads(text[start:])
    except json.JSONDecodeError as exc:
        raise EdaCliError("JSON 解析失败：{0}；原文前 200 字：{1}"
                          .format(exc, text[start:start + 200]))


class EdaCli:
    """一条进程一条命令的薄封装。不做后台常驻，不缓存会话。"""

    def __init__(self, exe_path=None, timeout_ms=120000):
        self.exe_path = Path(exe_path) if exe_path else self.detect()
        self.timeout_ms = int(timeout_ms)
        self.session_id = None
        self._owned_session = False
        self._tmp_dir = None

    # 找主程序 -----------------------------------------------------------

    @classmethod
    def detect(cls) -> Path:
        """跨机器找主程序：环境变量 > PATH > 常见安装位置 > 用户目录。

        四条路都找不到才报错，并且把每条查找途径写进错误信息，便于别人
        按说明把客户端装好或设好环境变量后重试。
        """
        # 1) 显式指定最优先，便于非标准安装位置
        env_path = os.environ.get(ENV_EXE_VAR, "").strip().strip('"')
        if env_path:
            candidate = Path(env_path)
            if candidate.is_file():
                return candidate

        # 2) PATH：国内版 lceda-pro，国际版 easyeda-pro
        for exe_name in ("lceda-pro.exe", "easyeda-pro.exe",
                         "lceda-pro", "easyeda-pro"):
            found = subprocess.run(["where", exe_name], capture_output=True,
                                   text=True, encoding="utf-8", errors="ignore")
            for line in (found.stdout or "").splitlines():
                path = Path(line.strip())
                if path.is_file():
                    return path

        # 3) 常见安装位置
        for candidate in DEFAULT_EXE_CANDIDATES:
            if candidate.is_file():
                return candidate

        # 4) 用户目录下的绿色版（本机实测 D:/lceda-pro 这类属于手动解压）
        for root in (Path.home(), Path("D:/"), Path("E:/"), Path("F:/")):
            for name in ("lceda-pro", "easyeda-pro"):
                candidate = root / name / (name + ".exe")
                if candidate.is_file():
                    return candidate

        tried = [ENV_EXE_VAR, "PATH", "常见安装位置", "用户目录与各盘符根目录"]
        raise EdaCliError(
            "找不到嘉立创EDA专业版主程序；已找过 {0}。请安装客户端，"
            "或把可执行文件路径设进环境变量 {1}".format("、".join(tried), ENV_EXE_VAR))

    def check_version(self) -> str:
        """校验 CLI 版本满足最低要求，返回版本号字符串。

        doctor 不直接给版本，从 exe 的 FileVersion 读；读不到就放行并在
        返回值里标注 unknown，不因为版本信息缺失而误拦。
        """
        version = ""
        try:
            import ctypes  # Windows 专有，非 Windows 上读不到就算 unknown
            from ctypes import wintypes

            class VSFIXEDFILEINFO(ctypes.Structure):
                _fields_ = [
                    ("dwSignature", wintypes.DWORD),
                    ("dwStrucVersion", wintypes.DWORD),
                    ("dwFileVersionMS", wintypes.DWORD),
                    ("dwFileVersionLS", wintypes.DWORD),
                    ("dwProductVersionMS", wintypes.DWORD),
                    ("dwProductVersionLS", wintypes.DWORD),
                    ("dwFileFlagsMask", wintypes.DWORD),
                    ("dwFileFlags", wintypes.DWORD),
                    ("dwFileOS", wintypes.DWORD),
                    ("dwFileType", wintypes.DWORD),
                    ("dwFileSubtype", wintypes.DWORD),
                    ("dwFileDateMS", wintypes.DWORD),
                    ("dwFileDateLS", wintypes.DWORD),
                ]

            size = ctypes.windll.version.GetFileVersionInfoSizeW(str(self.exe_path), None)
            if size:
                buffer = ctypes.create_string_buffer(size)
                ctypes.windll.version.GetFileVersionInfoW(str(self.exe_path), None, size, buffer)
                info = VSFIXEDFILEINFO()
                result_ptr = ctypes.c_void_p()
                result_len = wintypes.UINT()
                ok = ctypes.windll.version.VerQueryValueW(
                    buffer, "\\", ctypes.byref(result_ptr), ctypes.byref(result_len))
                if ok and result_ptr.value:
                    ctypes.memmove(ctypes.byref(info), result_ptr.value, ctypes.sizeof(info))
                    major = info.dwFileVersionMS >> 16
                    minor = info.dwFileVersionMS & 0xFFFF
                    patch = info.dwFileVersionLS >> 16
                    version = "{0}.{1}.{2}".format(major, minor, patch)
                if (major, minor, patch) < MIN_CLI_VERSION:
                    raise EdaCliError(
                        "客户端版本 {0} 太低，CLI 需要 >= {1}；请升级嘉立创EDA专业版"
                        .format(version, ".".join(str(x) for x in MIN_CLI_VERSION)))
        except (AttributeError, OSError, ValueError):
            version = "unknown"
        return version

    # 进程调用 -----------------------------------------------------------

    def _run(self, args, timeout_ms=None):
        """跑一条命令，返回解析后的信封。进程失败不等于命令失败，以信封为准。"""
        cmd = [str(self.exe_path)] + [str(a) for a in args]
        timeout = (timeout_ms or self.timeout_ms) / 1000.0
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            raise EdaCliError("命令超时（{0} 秒）：{1}".format(timeout, args[0]))

        stdout = proc.stdout or ""
        if not stdout.strip():
            stderr = (proc.stderr or "").strip()
            raise EdaCliError("命令无 stdout（exit={0}）：{1}"
                              .format(proc.returncode, stderr[:300]))
        return _extract_json(stdout)

    @staticmethod
    def _unwrap(envelope, action):
        """把 {ok:true,value:...} 拆成 value；ok:false 直接抛。"""
        if not envelope.get("ok"):
            error = envelope.get("error") or {}
            raise EdaCliError("{0} 失败：{1} {2}"
                              .format(action, error.get("code"), error.get("message")))
        return envelope.get("value")

    # 会话管理 -----------------------------------------------------------

    def ensure_session(self) -> str:
        """没有会话就开一个无窗口的；已有就复用。"""
        if self.session_id:
            return self.session_id
        value = self._unwrap(self._run(["open", "--headless", "true"]), "开会话")
        self.session_id = value["sessionId"]
        self._owned_session = True
        return self.session_id

    def open_path(self, project_path) -> str:
        """按本地工程路径打开（.eprj3 文件夹工程会与编辑器双向同步）。

        与 `open` 的区别：`open` 只起一个空编辑器，工程树要自己建；
        这里直接把磁盘上的现成工程挂进会话，适合"回看已生成的东西"。
        """
        source = Path(project_path)
        if not source.exists():
            raise EdaCliError("工程不存在：{0}".format(source))
        value = self._unwrap(
            self._run(["open", "--path", str(source), "--headless", "true"]), "按路径打开工程")
        self.session_id = value["sessionId"]
        self._owned_session = True
        return self.session_id

    def session_alive(self) -> bool:
        """会话还在不在——服务被关掉后 invoke 会报 session 不存在。"""
        if not self.session_id:
            return False
        value = self._unwrap(self._run(["session", "list"]), "列会话")
        return any(item.get("sessionId") == self.session_id for item in value or [])

    def stop(self) -> None:
        """只关本进程自己开的服务，不动用户已开的窗口。"""
        if self._owned_session:
            try:
                self._run(["stop"])
            except EdaCliError:
                pass
            self.session_id = None
            self._owned_session = False

    def doctor(self):
        """端点自检，返回端点名、是否连云端、版本是否匹配。"""
        return self._unwrap(self._run(["doctor"]), "doctor")

    def run_mode(self):
        """当前运行模式（offline / half_offline / online）。"""
        value = self._unwrap(self._run(["mode", "query"]), "查询模式")
        return value.get("mode")

    # 执行 JS ------------------------------------------------------------

    def invoke(self, code, args=None, timeout_ms=None):
        """跑一段 JS（函数体），返回其返回值。

        源码走临时文件而不是 --code：Windows 命令行有 32KB 上限，
        生成的代码一长就 ENAMETOOLONG。临时文件统一 UTF-8 无 BOM。
        """
        session = self.ensure_session()
        path = self._write_code(code)
        cmd = ["invoke", "--session", session, "--code-file", str(path)]
        if args is not None:
            cmd += ["--args", json.dumps(args, ensure_ascii=False)]
        cmd += ["--timeout", str(timeout_ms or self.timeout_ms)]
        return self._unwrap(self._run(cmd, timeout_ms), "执行 JS")

    def _write_code(self, code) -> Path:
        """把 JS 写到临时文件，UTF-8 无 BOM、LF。"""
        if self._tmp_dir is None:
            self._tmp_dir = Path(tempfile.mkdtemp(prefix="cubebridge-eda-"))
        handle, name = tempfile.mkstemp(suffix=".js", dir=str(self._tmp_dir))
        os.close(handle)
        path = Path(name)
        path.write_text(code, encoding="utf-8", newline="\n")
        return path

    def cleanup(self) -> None:
        """删掉本进程建的临时目录；用户自己的文件一个不碰。"""
        if self._tmp_dir and self._tmp_dir.is_dir():
            for item in self._tmp_dir.iterdir():
                try:
                    item.unlink()
                except OSError:
                    pass
            try:
                self._tmp_dir.rmdir()
            except OSError:
                pass
            self._tmp_dir = None
