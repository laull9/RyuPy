# 每个码点的起首位和续接位，按固定顺序输出；包含孤立代理项。
for start in range(0, 0x110000, 256):
    row = []
    for cp in range(start, start + 256):
        ch = chr(cp)
        first = ch.isidentifier()
        tail = ("_" + ch).isidentifier()
        if first:
            row.append("3" if tail else "2")
        else:
            row.append("1" if tail else "0")
    print("".join(row))
