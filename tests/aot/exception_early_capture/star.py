# 星实参/关键字和 callable 实例字段必须在求值展开之前捕获。
events=[]
class WorkError(Exception):
    def run(self, value, extra=0):
        events.append(("old", self.args[0], value, extra))
        return value+extra
def replacement(self, value, extra=0):
    events.append(("new", self.args[0], value, extra))
    return value-extra
e=WorkError("same")
def items():
    WorkError.run=replacement
    events.append("items")
    return [7]
def options():
    events.append("options")
    return {"extra": 2}
print(e.run(*items(), **options()), events)
events.clear()
print(e.run(*[7], **{"extra":2}), events)
events.clear()
try:
    e.missing(*items(), **options())
except Exception as err:
    print(type(err).__name__, events)
