"""普通显式异常走调用者；自动异常调用指定 hook 且不替换包围它的已处理异常。"""
import sys
calls = []
class Broken:
    def __del__(self): raise ValueError("intentional")
def hook(info):
    calls.append((info.exc_type is ValueError, str(info.exc_value), info.exc_traceback is not None,
                  info.object is Broken.__del__, info.err_msg is None))
try: sys.unraisablehook = hook
except NotImplementedError as e: print("hook refused", str(e))
else:
    def exercise():
        item=Broken()
        try: item.__del__()
        except ValueError as e: print("explicit",str(e),len(calls))
    try: raise KeyError("outer")
    except KeyError as outer:
        exercise()
        print("outer",sys.exc_info()[1] is outer)
    print("callbacks",calls)
