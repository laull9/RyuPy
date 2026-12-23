Existing="old"
if False:
    first=0
def peek():
    return Existing
try:
    class Existing:
        print("before", peek())
        import helper as first, deliberately_absent as missing
        print("never")
except ModuleNotFoundError:
    print("missing", Existing)
try:
    print(first)
except NameError:
    print("no leak")
try:
    class NewClass:
        import broken
except ValueError as exc:
    print(str(exc))
try:
    print(NewClass)
except NameError:
    print("not published")
import helper
print(helper.answer)
