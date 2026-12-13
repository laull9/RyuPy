"""3.12 冷执行：只记录当前真实源的普通函数，不把模块、类体或库调用计入。"""
import collections
import json
import runpy
import sys

entry, target = sys.argv[1:]
hits = collections.Counter()


def record(frame, event, arg):
    code = frame.f_code
    if event == "call" and code.co_filename == entry and code.co_flags & 1:
        hits[code.co_qualname, code.co_firstlineno] += 1


sys.setprofile(record)
runpy.run_path(entry, run_name="__main__")
sys.setprofile(None)
with open(target, "w") as stream:
    json.dump([[name, line, count] for (name, line), count in hits.items()], stream)
