"""禁用的 stdout 不能触发分隔符验证或值转换；文件对象上的任意异常必须原样传播。"""
import sys
events=[]
class Flag:
    def __bool__(self): events.append("bool");return True
class Payload:
    def __str__(self): events.append("wrong");raise AssertionError()
old=sys.stdout
try:
    sys.stdout=None
    result=print(Payload(),sep=123,end=789,flush=Flag())
finally: sys.stdout=old
print(result is None,events)
