# 两个独立码点与同 UTF-16 内容的单码点不能混为一谈。
for text in ("\t\ud801\udc00\tx", "\t𐐀\tx", "\ud801\t\udc00",
             "\ud801\t\udc00\ud801\udc00\t𐐀", "\ud801\t𐐀\r\n\t\udc00"):
    for size in (-1, 0, 1, 4, 8):
        expanded = text.expandtabs(size)
        print(size, len(expanded), [ord(c) for c in expanded])
