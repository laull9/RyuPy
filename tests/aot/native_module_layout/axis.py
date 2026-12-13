"""Direct module carrier; no private identifiers or third-party imports."""
import sys
import types


class Local(types.ModuleType):
    def __init__(self, name, token):
        self.token = token
        super().__init__(name)

    def __getattr__(self, key):
        return (self.token, key)


a = Local("axis_instance", 7)
b = Local("axis_instance", 8)
print(type(a) is Local, isinstance(a, types.ModuleType), issubclass(Local, types.ModuleType))
print(a.__dict__ is not b.__dict__, a.__name__, "axis_instance" in sys.modules)
print(a.x, b.x)
