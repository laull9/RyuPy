events = []
handler = None


def template(source, filename, env):
    local = {}
    compiled = compile(source, filename, "exec")
    exec(compiled, env, local)
    return local["project"]


def install(func, generated):
    func.__code__=generated.__code__
    events.append(("prior", func("warm")))
    func.__globals__.update(generated.__globals__)
    return func


def pair():
    def bootstrap(*args, _owner=None, **kwargs):
        events.append(("enter", _owner.__code__.co_name))
        install(_owner, initial)
        nested = alias(*args, **kwargs)
        events.append(("leave", _owner.__code__.co_name))
        return nested
    return bootstrap


def a(*args, **kwargs):
    return "a",args,kwargs


def b(*args, **kwargs):
    return "b",args,kwargs


def fail(*args, **kwargs):
    raise ValueError("target")


def exercise(source):
    global handler, initial, alias
    handler = b
    env={"handler": a}
    initial = template(source, "unit.source", env)
    print(initial.__globals__ is env, "__builtins__" in env, initial.__code__.co_filename)
    print(initial(1,2,3,mode=None))
    wrapped=pair()
    alias=wrapped
    first=wrapped.__code__
    kw=wrapped.__kwdefaults__
    kw["mode"]="cold"
    kw["_owner"]=wrapped
    defaults=(None,7)
    wrapped.__defaults__=defaults
    print(wrapped("A",extra=9),events)
    print(wrapped is alias, wrapped.__code__ is initial.__code__, wrapped.__name__, wrapped.__defaults__ is defaults, wrapped.__kwdefaults__ is kw, handler is a)
    handler=b
    kw["mode"]=None
    print(alias("B",x=4),initial("A",None,7,mode=1))
    env["handler"]=fail
    try:
        initial("X",2,3,mode=None)
    except ValueError as e:
        print(str(e))
    print(alias("still-b"))
    try:
        alias()
    except TypeError as e:
        print(str(e))
    alias.__code__=first
    print(alias.__code__.co_name)
