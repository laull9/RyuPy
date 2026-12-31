"""CP-only nested/renamed type-name oracle; native nested/reflection held."""
import math

class Outer:
    class Inner:
        def __float__(self):
            return 3

def create():
    class Local:
        def __float__(self):
            return 3
    return Local()

class BeforeRename:
    def __float__(self):
        return 3

class 非常长的类名字非常长的类名字非常长的类名字非常长的类名字:
    def __float__(self):
        return 3

BeforeRename.__name__ = "AfterRename"
for label, value in [
    ("nested", Outer.Inner()),
    ("local", create()),
    ("renamed", BeforeRename()),
    ("unicode-long", 非常长的类名字非常长的类名字非常长的类名字非常长的类名字()),
]:
    try:
        math.sqrt(value)
    except Exception as exc:
        print(label, type(value).__name__, type(exc).__name__, str(exc))
print("finished nested oracle")
