# 先求值三个参数，再为运行期零步长抛出 ValueError；循环体至多执行一次。
def mark(tag: int, value: int) -> int:
    print("arg", tag)
    return value

def probe(begin: int, end: int, stride: int) -> int:
    for i in range(mark(1, begin), mark(2, end), mark(3, stride)):
        print("body", i)
        break
    else:
        print("else")
    return 7

try:
    print("returned", probe(3, 0, 0))
except ValueError as exc:
    print("caught", str(exc))
try:
    print("returned", probe(0, 3, 0))
except ValueError as exc:
    print("caught", str(exc))
try:
    print("returned", probe(2, 2, 0))
except ValueError as exc:
    print("caught", str(exc))

print("returned", probe(3, 0, -2))
print("returned", probe(0, 3, 2))
print("returned", probe(2, 2, -2))
