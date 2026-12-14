"""Independent inputs and import consumers. No copied third-party module."""
CASES = {
    'main': '''from ppwarn import PyparsingWarning as W, PyparsingDeprecationWarning as D, PyparsingDiagnosticWarning as G
print(D.__mro__==(D,W,UserWarning,DeprecationWarning,Warning,Exception,BaseException,object))
print(issubclass(D,W),issubclass(D,DeprecationWarning),issubclass(G,DeprecationWarning))
x=D('identity')
try:
    raise x
except W as e:
    print(e is x)
try:
    raise x
except DeprecationWarning as e:
    print(e is x)
try:
    raise x
except G:
    print('BAD: sibling')
except DeprecationWarning as e:
    print(e is x)
''',
    'direct': '''from ppwarn import PyparsingWarning as W, PyparsingDeprecationWarning as D, PyparsingDiagnosticWarning as G
print(W.__module__,W.__qualname__,W.__doc__)
print(D.__module__,D.__qualname__,D.__doc__)
print(G.__module__,G.__qualname__,G.__doc__)
print(D.__bases__==(W,DeprecationWarning))
d=D("a",3)
print(type(d) is D,isinstance(d,D),isinstance(d,W),isinstance(d,DeprecationWarning),isinstance(d,UserWarning),isinstance(d,G),d.args)
try:
    raise d
except DeprecationWarning as err:
    print(err is d)
except Exception:
    print("BAD")
''',
    'dynamic': '''from ppwarn import PyparsingWarning as W, PyparsingDeprecationWarning as D, PyparsingDiagnosticWarning as G
def caught(target, x):
    try:
        raise x
    except target as e:
        return e is x
    except Exception:
        return False
print(caught(W,D("x")),caught(UserWarning,D("x")),caught(DeprecationWarning,D("x")),caught((G,DeprecationWarning),D("x")),caught(G,D("x")))
print(caught(D,G("x")),caught(DeprecationWarning,G("x")),caught(W,G("x")))
class Reversed(DeprecationWarning,W):
    pass
print(Reversed.__base__ is DeprecationWarning,D.__base__ is W)
print(Reversed.__mro__==(Reversed,DeprecationWarning,W,UserWarning,Warning,Exception,BaseException,object))
print(caught(W,Reversed("x")),caught(UserWarning,Reversed("x")),caught(DeprecationWarning,Reversed("x")),caught(D,Reversed("x")))
''',
    'independent': '''class Project(RuntimeWarning):
    """parent"""
class Mode(Project, FutureWarning):
    """child"""
print(Mode.__doc__,Mode.__module__,Mode.__qualname__,Mode.__bases__==(Project,FutureWarning))
print(Mode.__mro__==(Mode,Project,RuntimeWarning,FutureWarning,Warning,Exception,BaseException,object))
x=Mode("x")
try:
    raise x
except Project as e:
    print(e is x)
try:
    raise x
except FutureWarning as e:
    print(e is x)
try:
    raise x
except RuntimeWarning as e:
    print(e is x)
try:
    raise x
except SyntaxWarning:
    print("BAD")
except (Project,FutureWarning) as e:
    print(e is x)
''',
    'body': '''events=[]
class A(UserWarning):
    "one"
class B(A,DeprecationWarning):
    "two"
    events.append("ran")
    "later"
print(A.__doc__, B.__doc__,events)
''',
    'rebinding': '''class A(UserWarning):
    pass
class D(A,DeprecationWarning):
    pass
x=D("x")
def f(v):
    try:
        raise v
    except A as e:
        print(e is v)
    except DeprecationWarning as e:
        print("second",e is v)
f(x)
class Other(SyntaxWarning):
    pass
A=Other
f(x)
''',
    'handler_rebind': '''class Parent(UserWarning):
    pass
class Product(Parent, DeprecationWarning):
    pass
x=Product("x")
def handler():
    try:
        raise x
    except (Parent, SyntaxWarning) as e:
        print("first",e is x)
    except DeprecationWarning as e:
        print("second",e is x)
handler()
old=Parent
class New(UserWarning):
    pass
Parent=New
handler()
Parent=old
handler()
''',
    'closure': '''from ppwarn import PyparsingDeprecationWarning as D, PyparsingWarning as W
def outer():
    target=W
    def run():
        try:
            raise x
        except target as err:
            print("first",err is x)
        except DeprecationWarning as err:
            print("second",err is x)
    x=D("x")
    run()
    target=RuntimeWarning
    run()
    target=W
    run()
outer()
''',
    'late_handler': '''from ppwarn import PyparsingDeprecationWarning as D, PyparsingWarning as W
x=D("x")
def handler():
    try:
        raise x
    except DeprecationWarning as e:
        print("first",e is x)
    except W as e:
        print("second",e is x)
DeprecationWarning=SyntaxWarning
handler()
''',
    'broken_tuple': '''class Parent(UserWarning):
    pass
class D(Parent,DeprecationWarning):
    pass
x=D("x")
def handler():
    try:
        try:
            raise x
        except (DeprecationWarning,Parent):
            print("caught")
    except TypeError as e:
        print("invalid",e.__context__ is x)
handler()
Parent=123
handler()
''',
    'late_global': '''class W(UserWarning):
    pass
class D(W, DeprecationWarning):
    pass
x=D()
def change():
    global W
    W=RuntimeWarning
def handler():
    try:
        raise x
    except W as e:
        print("first",e is x)
    except DeprecationWarning as e:
        print("second",e is x)
handler()
change()
handler()
''',
    'pure': '''class M(UserWarning, DeprecationWarning):
    pass
v=M()
print(M.__mro__==(M,UserWarning,DeprecationWarning,Warning,Exception,BaseException,object))
try:
    raise v
except DeprecationWarning as e:
    print(e is v)
''',
    'pure_second': '''class M(FutureWarning, RuntimeWarning):
    "message"
x=M()
print(M.__doc__, M.__base__ is FutureWarning, M.__bases__==(FutureWarning, RuntimeWarning))
print(M.__mro__==(M,FutureWarning,RuntimeWarning,Warning,Exception,BaseException,object))
print(type(x) is M,isinstance(x,FutureWarning),isinstance(x,RuntimeWarning),isinstance(x,UserWarning))
try:
    raise x
except RuntimeWarning as e:
    print(e is x)
''',
    'single': '''class W(UserWarning):
    pass
x=W("test")
try:
    raise x
except UserWarning as e:
    print(e is x)
''',
    'plain': '''class W:
    pass
class E:
    pass
class D(W,E):
    pass
print("created")
''',
    'fake_builtin': '''class Parent(UserWarning):
    pass
class Rebound:
    pass
DeprecationWarning=Rebound
class D(Parent,DeprecationWarning):
    pass
print(D.__bases__==(Parent,Rebound),issubclass(D,Rebound))
''',
    'shadow_leaf': '''class UserWarning:
    pass
class A(UserWarning):
    pass
class B(A,DeprecationWarning):
    pass
print(B.__base__ is A,issubclass(B, UserWarning))
''',
    'broader': '''class A(UserWarning):
    pass
class Bad(A,ValueError):
    pass
print(Bad.__bases__==(A, ValueError), Bad.__base__ is A,
      Bad.__mro__==(Bad,A,UserWarning,Warning,ValueError,Exception,BaseException,object))
''',
    'incompatible': '''class A(UserWarning):
    pass
class Bad(A,list):
    pass
print("BAD: constructed")
''',
    'duplicate': '''class A(UserWarning):
    pass
class D(A,A):
    pass
print("BAD")
''',
    'same': '''class A(UserWarning):
    pass
class B(A,UserWarning):
    pass
print(B.__bases__==(A,UserWarning), B.__base__ is A,
      B.__mro__==(B,A,UserWarning,Warning,Exception,BaseException,object))
''',
    'inherited': '''class W(UserWarning):
    pass
class D(W,DeprecationWarning):
    pass
class Child(D):
    pass
v=Child()
print(isinstance(v,D), isinstance(v,W),isinstance(v,DeprecationWarning))
''',
    'unsupported': '''class A(UserWarning):
    pass
class D(A,DeprecationWarning):
    def __init__(self):
        self.x=7
print(D().x)
''',
    'delayed': '''class A(UserWarning):
    pass
class D(A, DeprecationWarning):
    pass
x=D()
def f():
    try:
        raise x
    except A:
        print("old")
    except DeprecationWarning:
        print("second")
f()
def action():
    global A
    if True:
        A=FutureWarning
action()
f()
''',
    'erase': '''class A(UserWarning):
    pass
class D(A, DeprecationWarning):
    pass
x=D()
def f():
    try:
        raise x
    except A:
        print("old")
    except DeprecationWarning:
        print("second")
f()
old=A
del A
try:
    f()
except NameError as e:
    print("gone",e.__context__ is x)
A=old
f()
''',
    'import_only': '''import ppwarn
print('imported')
''',
    'external': '''import subject as s
old=s.Parent
s.local()
s.Parent=RuntimeWarning
s.local()
s.Parent=old
s.local()
''',
}

SUBJECT = '''class Parent(UserWarning):
    pass
class D(Parent,DeprecationWarning):
    pass
x=D('value')
def local():
    try:
        raise x
    except Parent as e:
        print("first",e is x)
    except DeprecationWarning as e:
        print("second",e is x)
'''
