"""CubeBridge 异常定义。

所有对外抛出的异常都从 CubebridgeError 派生，调用方只需捕获这一个基类
就能区分"我方判定的失败"与"未预期的崩溃"。
"""


class CubebridgeError(Exception):
    """所有可预期错误的基类。"""


class IocFormatError(CubebridgeError):
    """`.ioc` 内容不合法：缺字段、计数对不上、版本不支持。"""


class PinmapError(CubebridgeError):
    """引脚映射表数据本身有问题，或契约与映射表断言失败。"""


class EdaCliError(CubebridgeError):
    """EDA 命令行调用失败：找不到主程序、命令超时、返回 ok:false。"""


class GenerateError(CubebridgeError):
    """生成原理图失败：器件搜不到、坐标算错、网表对不上。"""
