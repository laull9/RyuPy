# 原生实验负向控制，不能作为 CP 一致率正例。由驱动在空目录预放唯一哨兵。
import builtins
import codecs
import sys

path = "样 本.txt"
saved = codecs.open
name = sys.argv[1]

def trap(*args, **kwargs):
    raise RuntimeError("shadow called")

def deny():
    try:
        saved(path, "w", "utf-8")
    except NotImplementedError:
        print("binding denied", name)
        return
    raise RuntimeError("shadow bypass")

if name == "lookup":
    codecs.lookup = trap
    if codecs.lookup is not trap: raise RuntimeError("not bound")
    deny()
elif name == "StreamReaderWriter":
    codecs.StreamReaderWriter = trap
    if codecs.StreamReaderWriter is not trap: raise RuntimeError("not bound")
    deny()
elif name == "builtins":
    codecs.builtins = trap
    if codecs.builtins is not trap: raise RuntimeError("not bound")
    deny()
elif name == "open":
    codecs.open = trap
    if codecs.open is not trap: raise RuntimeError("not bound")
    deny()
elif name == "builtins.open":
    try:
        builtins.open = trap
    except NotImplementedError:
        print("write denied", name)
    else:
        raise RuntimeError("unverified builtins behavior")
elif name == "module-dict":
    try:
        d = codecs.__dict__
    except AttributeError:
        print("no dictionary", name)
    else:
        raise RuntimeError("unexpected module dict")
else:
    modes = ("x", "w+", "r+", "rb+", "w+b", "a", "wt", "", "br", "bw")
    encodings = ("", "ascii", "utf-16", "unknown", "utf-8\0", "utf 8", None, 7)
    i = int(name)
    try:
        if i < 10: saved(path, modes[i], "utf8")
        elif i < 18: saved(path, "w", encodings[i-10])
        elif i == 18: saved(path, "w")
        elif i == 19: saved(path, "w", "utf8", "ignore")
        elif i == 20: saved(path, "r", "utf8", "xmlcharrefreplace")
        elif i == 21: saved(path, "w", "utf8", "strict", 0)
        else: raise RuntimeError("unknown")
    except NotImplementedError:
        print("argument denied", name)
    else:
        raise RuntimeError("destructive unsupported operation")
