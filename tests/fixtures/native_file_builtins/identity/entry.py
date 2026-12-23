import sys
owner = sys.modules["__main__"]
early = sys.modules["builtins"]
canonical = __builtins__
print("preload", early is canonical, owner.__builtins__ is canonical)
import builtins
import ordinary
print("module", early is builtins, type(canonical).__name__, canonical.__name__)
table = ordinary.namespace()
print("import", type(table).__name__, table is ordinary.namespace(), table is canonical.__dict__, table["len"] is canonical.len)
print("call", canonical.len([1, 2]), ordinary.count())
