# 混合实数运算、反向运算、符号与数值键（不得把大整数先降为浮点数再比较）。
z = complex(3, 4)
w = complex(2, -1)
print(z+w, z-w, z*w, z/w, w/z)
print(z+2, 2-z, z*2.0, 3/z, z/4)
print(complex(-0., -0.) * 2, complex(-0., -0.) / 2, complex(0., -0.) + 2)
a = z
z += 2
print(a, z, z is a)
x = complex(1)
print(x == 1, x == True, 1.0 == x, x != complex(1, 2), x == "1")
print(hash(x), hash(complex(-1)), hash(w), hash(complex(0.5, -1.5)))
d = {x: "hit", w: 9}
print(d[True], d[1.0], d[complex(2, -1)], len({x, 1, 1.0, True}))
n = 9007199254740993
print(complex(n) == n, complex(n) == n - 1, hash(complex(n)) == hash(n - 1))
print(complex(18446744073709554689).real)
for a, b in [(z, 0), (2, complex())]:
    try:
        print(a/b)
    except ZeroDivisionError as exc:
        print(str(exc))
try:
    print(w < z)
except TypeError:
    print("unordered")
