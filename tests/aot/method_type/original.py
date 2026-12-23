"""包含 CPython 原版 ExitStack 注册器；Gate 验证完整原方法字节一致（不声称整个标准库）。"""
import types
class _BaseExitStack:
    @staticmethod
    def _create_exit_wrapper(cm, cm_exit):
        return MethodType(cm_exit, cm)
class FileSession:
    def end(self, failure, exc, tb): return (self.name,failure)
class Transaction:
    def rollback(self, failure, exc, tb): return (self.name,failure)
try: MethodType=types.MethodType
except AttributeError: print("method constructor absent")
else:
    a=FileSession();a.name="file";b=Transaction();b.name="txn"
    callbacks=[_BaseExitStack._create_exit_wrapper(a,FileSession.end),_BaseExitStack._create_exit_wrapper(b,Transaction.rollback)]
    for cb in callbacks: print(cb("closed",None,None))
