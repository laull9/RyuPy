# 只用两个固定解释器共有的判定；关键字仍是标识符。
for name in ("", "_", "class", "9a", "a9", "--count", "--help", "count", "a-b",
             "中文", "℘", "a·", "·a", "á", "́a", "²", "a²", "ͺ", "𐐀", "🙂"):
    check = name.isidentifier
    print(name, name.isidentifier(), check(), str.isidentifier(name))
