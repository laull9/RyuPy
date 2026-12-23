# 通用原生异常初始化协议；每个独立场景保留失败，不依赖第三方源码。
events = []

class DomainFault(Exception):
    def __init__(self, label, payload):
        events.append("domain")
        super().__init__(label, payload)
        self.label = label

class ServiceFault(DomainFault):
    def __init__(self, payload):
        events.append("service")
        super().__init__("service", payload)
        self.marker = True

class FatalFault(BaseException):
    def __init__(self, payload):
        super().__init__(payload)
        self.flag = True

class PassiveFault(Exception):
    pass

class UnrelatedFault(Exception):
    pass

def check(label, action):
    try:
        action()
    except BaseException as err:
        print("failed", label, type(err).__name__, str(err))

def construct_direct():
    events.clear()
    payload = []
    value = DomainFault("direct", payload)
    print("direct", type(value) is DomainFault, isinstance(value, Exception),
          value.label, value.args == ("direct", payload), value.args[1] is payload,
          value.args is value.args, events)
    old = value.args
    result = value.__init__("reset", payload)
    print("direct reset", result is None, old[0], value.args[0],
          old is not value.args, value.args is value.args, events)

def construct_chain():
    events.clear()
    payload = []
    value = ServiceFault(payload)
    print("chain", type(value) is ServiceFault, isinstance(value, DomainFault),
          value.marker, value.label, value.args[0], value.args[1] is payload, events)
    # 实际从指定真实用户类后开始查找，选择中间用户函数而非根初始化器。
    before = value.args
    user = super(ServiceFault, value).__init__
    print("user method", user.__self__ is value, user.__func__ is DomainFault.__init__)
    user("explicit", payload)
    # 真正越过用户方法：root wrapper不应再次调用DomainFault初始化。
    root = super(DomainFault, value).__init__
    fresh = super(DomainFault, value).__init__
    print("root wrapper", type(root).__name__, root.__name__, root.__qualname__,
          root.__objclass__ is Exception, root.__self__ is value, root is not fresh,
          root == fresh, hash(root) == hash(fresh))
    print("root reset", root(payload) is None, value.args[0] is payload,
          value.args is value.args, before[0], value.label, events)
    raise value

def chain_catch():
    try:
        construct_chain()
    except DomainFault as err:
        print("caught actual", type(err) is ServiceFault, err.args[0] is not None, err.marker)

def plain_root():
    value = PassiveFault("prior")
    old = value.args
    root = Exception.__init__
    print("root descriptor", type(root).__name__, root.__qualname__,
          root.__objclass__ is Exception, root is Exception.__init__)
    print("root direct", root(value, "new", 7) is None, value.args, old,
          value.args is value.args)
    bound = value.__init__
    print("passive bound", type(bound).__name__, bound.__self__ is value,
          bound.__objclass__ is Exception, bound() is None, value.args,
          value.args is value.args)
    BaseException.__init__(value, "base")
    print("base bypass", value.args)
    builtin = Exception("x")
    args = builtin.args
    print("builtin bound", builtin.__init__("new") is None, builtin.args, args,
          builtin.args is builtin.args)

def fatal_root():
    payload = []
    value = FatalFault(payload)
    print("fatal", isinstance(value, BaseException), isinstance(value, Exception),
          value.flag, value.args[0] is payload, value.args is value.args)
    BaseException.__init__(value, 12)
    print("fatal bypass", value.args)
    try:
        Exception.__init__(value, "wrong owner")
    except TypeError as err:
        print("fatal unrelated", str(err), value.args)

def failures():
    value = PassiveFault("unchanged")
    old=value.args
    for label, action in (
        ("no receiver", lambda: Exception.__init__()),
        ("wrong receiver", lambda: Exception.__init__(object(), x=1)),
        ("keywords", lambda: Exception.__init__(value, x=1)),
        ("explicit unrelated", lambda: super(UnrelatedFault, value).__init__("bad")),
    ):
        try:
            action()
        except TypeError as err:
            print("TypeError", label, str(err), value.args is old)
        except BaseException as err:
            print("wrong exception", label, type(err).__name__, str(err), value.args)
    print("failure prefix", old is value.args, old)

check("direct", construct_direct)
check("chain", chain_catch)
check("plain", plain_root)
check("fatal", fatal_root)
check("failures", failures)
