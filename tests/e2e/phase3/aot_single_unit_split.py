# 对照单个非代理码元，含空字段、代理边界、绑定与参数展开。
pair = "\ud83d\ude00,x"
scalar = "\U0001f600,x"
print(len(pair.split(",")[0]), len(scalar.split(",")[0]))
print(len(pair.split(sep=",")[0]), len(pair.split(",", -1)[0]))
print(len(pair.split(",", 1)[0]), len(pair.split(",x")[0]))
print("a::b::".split("::"))
for sep in [",", "界", "\0", "\n"]:
    line = sep + "a" + sep + sep + "b" + sep
    saved = line.split
    print(line.split(sep), saved(sep), line.split(*[sep]), str.split(line, sep))
    print(line.split(sep, 1), line.split(sep, 0), len(line.split(sep)))
try:
    "a".split("")
except ValueError:
    print("empty")
try:
    "a".split(1)
except TypeError:
    print("type")
