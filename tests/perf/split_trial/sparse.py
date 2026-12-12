# 100k 码元，开头附近 0/1/3/4 个分隔符。位置、长度、重复次数均固定。
for n in [0, 1, 3, 4]:
    text = "x" * 100 + "," * n + "x" * (99900 - n)
    total = 0
    for i in range(200):
        fields = text.split(",")
        total += len(fields) + len(fields[0]) + len(fields[-1])
    print(n, total)
