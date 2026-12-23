"""只归一化固定上游 Agg show 提示的来源，不忽略其他 stderr。"""
import os

MESSAGE = b'UserWarning: FigureCanvasAgg is non-interactive, and thus cannot be shown'


def matching_stderr(actual, expected, gallery, *, windows=False, macos=False):
    """警告必须同时出现；其余平台仍按原始字节严格相等。"""
    if actual == expected:
        return True
    if not (windows or macos):
        return False
    # Windows 流可能使用 CRLF；只允许已知样式中的完整换行，不全局清洗 stderr。
    endings = (b'\n', b'\r\n') if windows else (b'\n',)
    for newline in endings:
        oracle = os.fsencode(gallery) + b':101: ' + MESSAGE + newline + b'  plt.show()' + newline
        compiled = b'sys:1: ' + MESSAGE + newline
        if expected == oracle and actual == compiled:
            return True
    return False
