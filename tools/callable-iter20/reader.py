# 标准库文档中的定长二进制块读取形式，不加载项目源文件。
from functools import partial

with open("payload.bin", "rb") as f:
    blocks = iter(partial(f.read, 64), b"")
    for block in blocks:
        print(len(block), block[0], block[-1])
    print(next(blocks, "EOF"), next(blocks, "EOF"))
