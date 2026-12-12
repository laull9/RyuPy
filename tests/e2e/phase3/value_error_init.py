# ValueError 显式根初始化器只替换 args，不重入派生初始化器或格式化参数。
class Text:
    def __str__(self):
        print("format")
        return "formatted"

class Fault(ValueError):
    def __init__(self, arg):
        print("enter")
        self.tag = 9
        ValueError.__init__(self, arg)

class Leaf(Fault):
    pass

init = ValueError.__init__
print(init is ValueError.__init__, init.__name__, init.__objclass__ is ValueError)
item = Text()
e = Leaf(item)
print(e.args is e.args, e.args[0] is item, e.tag)
print(str(e))
marker = []
old = e.args
print(init(e, marker) is None, old is e.args, e.args[0] is marker)
marker.append(7)
print(str(e), repr(e))
print(init(e, "two", 2), e.args, str(e), repr(e))
print(init(e), e.args, str(e), repr(e))
cause = TypeError("cause")
try:
    raise cause
except TypeError:
    try:
        raise e from cause
    except ValueError as caught:
        previous = caught.__traceback__
        ValueError.__init__(caught, "again")
        print(e is caught, e.tag, type(e) is Leaf, e.args, str(e))
        print(e.__context__ is cause, e.__cause__ is cause, e.__suppress_context__, e.__traceback__ is previous)
saved = e.args
try:
    init(e, "lost", msg="x")
except TypeError as err:
    print(str(err), e.args is saved)
try:
    init(TypeError(), bad=1)
except TypeError as err:
    print(str(err))
try:
    init()
except TypeError as err:
    print(str(err))
value = ValueError("old")
ValueError.__init__(value, 1, 2)
print(value.args, str(value), repr(value))

def record(n, argument):
    print("arg", n)
    return argument

try:
    ValueError.__init__(record(1, value), record(2, "ignored"), fail=record(3, 0))
except TypeError as error:
    print(str(error), value.args)
try:
    ValueError.__init__(None)
except TypeError as error:
    print(str(error))

class Broken:
    def __str__(self):
        raise TypeError("deferred")

problem = Fault(Broken())
try:
    print(str(problem))
except TypeError as error:
    print(str(error))
init(problem, "recovered")
print(str(problem))
