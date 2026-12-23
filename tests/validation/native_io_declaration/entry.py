"""跨文件真实类与继承后的普通类级语义；不把未实现的实例布局混入正例。"""
import io
import sys
import declarations

Journal = declarations.Journal
Revision = declarations.Revision
root = io.TextIOWrapper
print(Journal.__base__ is root, Revision.__base__ is Journal)
print(Journal.__bases__ is Journal.__bases__, Revision.__mro__ is Revision.__mro__)
print(Revision.__mro__[2:] == root.__mro__, tuple(Revision.mro()) == Revision.__mro__)
temporary = Revision.mro()
temporary.clear()
print(len(Revision.__mro__), Revision.marker is not Journal.marker, Revision.__del__ is Journal.__del__)
print(issubclass(Revision, Journal), issubclass(Revision, root), issubclass(Revision, io.TextIOBase), issubclass(Revision, io.IOBase))
print(isinstance(sys.stdout, Journal), isinstance(sys.stdout, Revision), isinstance(sys.stdout, root))
print(Journal.label, Revision.label)
Journal.label = "new"
del Revision.label
print(Revision.label, Journal.label)
class TextIOWrapper:
    pass
io.TextIOWrapper = TextIOWrapper
class Ordinary(io.TextIOWrapper):
    def text(self): return 17
print(Ordinary().text(), issubclass(Ordinary, TextIOWrapper), issubclass(Ordinary, root))
io.TextIOWrapper = root
print(Journal.__base__ is root)
