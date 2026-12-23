import sys

get = sys.getrecursionlimit
limit = get()
print(limit)
try:
    get(1)
except TypeError:
    print("positional rejected")
try:
    get(depth=0)
except TypeError:
    print("keyword rejected")


def descend(n):
    if not n:
        return 17
    return descend(n - 1)


if limit < 200:
    print(descend(limit - 2))
    try:
        descend(limit - 1)
    except RecursionError:
        print("limit reached")
    print(descend(limit - 2), get())


def replacement():
    return -1


sys.getrecursionlimit = replacement
print(sys.getrecursionlimit(), get())
