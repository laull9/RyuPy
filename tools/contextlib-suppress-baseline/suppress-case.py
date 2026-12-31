if CASE == "matching":
    from contextlib import suppress
    x = KeyError("same")
    with suppress(KeyError) as entered:
        print("enter-none", entered is None)
        raise x
    print("matching",str(x))
    with suppress(LookupError):
        raise IndexError("child")
    print("ancestor")
    with suppress(TypeError, ValueError, KeyError, ValueError):
        raise ValueError("multi")
    print("varargs")
    with suppress(StopIteration):
        raise StopIteration("stop")
    print("stop")
    with suppress(BaseException):
        raise KeyboardInterrupt("interrupt")
    print("root")
    with suppress(KeyError):
        print("normal")
    print("done")
elif CASE == "nonmatching":
    from contextlib import suppress
    x=ValueError("same")
    try:
        with suppress(TypeError):
            raise x
    except ValueError as y:
        print("mismatch", x is y)
    x=KeyError("empty")
    try:
        with suppress():
            raise x
    except KeyError as y:
        print("empty",x is y)
    x=KeyboardInterrupt("not exception")
    try:
        with suppress(Exception):
            raise x
    except KeyboardInterrupt as y:
        print("root-mismatch",x is y)
    s=suppress(ValueError)
    with s:
        with s:
            raise ValueError("inner")
        print("inner after")
        raise ValueError("outer")
    with s:
        raise ValueError("reused")
    print("reused")
elif CASE == "direct":
    from contextlib import suppress
    s=suppress(LookupError)
    a=s.__enter__()
    print("enter",a is None)
    x=KeyError("real")
    y=ValueError("real")
    print("true",s.__exit__(KeyError,x,None))
    print("false",s.__exit__(ValueError,y,None))
    z=s.__exit__(None,None,None)
    print("normal-return",repr(z),bool(z))
elif CASE == "stack":
    from contextlib import suppress, ExitStack
    def note(kind, value, tb):
        print("note",kind is None,value is None,tb is None)
    def callback():
        print("callback")
        return True
    x=ValueError("same")
    with ExitStack() as stack:
        stack.push(note)
        print("enter",stack.enter_context(suppress(ValueError)) is None)
        stack.callback(callback)
        raise x
    print("escaped none")
    try:
        with ExitStack() as stack:
            stack.enter_context(suppress(KeyError))
            stack.callback(callback)
            raise x
    except ValueError as y:
        print("callback no suppression",x is y)
elif CASE == "ordinary":
    class Context:
        def __init__(self, suppress_it):
            self.suppress_it=suppress_it
        def __enter__(self):
            print("enter")
            return None
        def __exit__(self,t,v,b):
            print("exit",t is ValueError,v is x)
            return self.suppress_it
    x=ValueError("same")
    with Context(True) as entered:
        print("entered",entered is None)
        raise x
    print("done")
    try:
        with Context(False):
            raise x
    except ValueError as y:
        print("identity",x is y)
elif CASE == "cp_held":
    from contextlib import suppress, AbstractContextManager
    s=suppress((KeyError,(TypeError,ValueError)))
    print("nested",s.__exit__(ValueError,ValueError("x"),None))
    s=suppress(ValueError,1)
    print("mixed-early",s.__exit__(ValueError,ValueError("x"),None))
    try:
        s.__exit__(TypeError,TypeError("x"),None)
    except TypeError as e:
        print("mixed-late",type(e).__name__,str(e))
    events=[]
    class Meta(type):
        def __subclasscheck__(cls,typ):
            events.append(typ.__name__)
            return typ is ValueError
    class Hook(metaclass=Meta):
        pass
    print("hook",suppress(Hook).__exit__(ValueError,ValueError("x"),None),events)
    class Local(ValueError): pass
    print("local",suppress(ValueError).__exit__(Local,Local("x"),None))
    print("abc",issubclass(suppress,AbstractContextManager),isinstance(suppress(),AbstractContextManager))
    print("metadata",suppress.__module__,suppress.__name__,suppress.__qualname__)
elif CASE == "cp_group":
    from contextlib import suppress
    try:
        with suppress(ValueError):
            raise ExceptionGroup("group",[ValueError("yes"),TypeError("no")])
    except ExceptionGroup as remaining:
        print("remaining",remaining.message,len(remaining.exceptions),type(remaining.exceptions[0]).__name__)
