def replacement(n):
    print("called", n)
    return [41]
range = range
def arg():
    global range
    range = replacement
    return 3
for i in range(arg()):
    print("before", i)
for i in range(3):
    print("after", i)
