# 多段 f-string：从左到右，每个表达式、动态规格、格式化和转换只执行一次。
events = []


class Field:
    def __init__(self, name):
        self.name = name

    def __format__(self, spec):
        events.append("format:" + self.name + ":" + spec)
        if self.name == "stop":
            raise ValueError("stop")
        return self.name

    def __repr__(self):
        events.append("repr:" + self.name)
        return "R"


def field(name):
    events.append("value:" + name)
    return Field(name)


def width():
    events.append("width")
    return 3


print(f"{field('a'):>{width()}}:{field('b')!r}:{field('c')}")
print(events)
events.clear()
try:
    print(f"{field('ok')}{field('stop')}{field('skipped')}")
except ValueError as error:
    print(str(error), events)


def glue(a, b, c):
    return f"{a}{b}{c}"


print(glue("", "", ""), glue("A", "", "B"), glue("甲", "🦊", "乙"))
print(f"<{42}>.", f"{42}!", f"{42}")
# 独立代理跨空段、左边界和右边界，已有旁表文本嵌入后仍然是两个码点。
high = "\ud83d"
low = "\ude00"
pair = glue(high, "", low)
print(len(pair), pair == "😀", len(glue(high, low, ".")), len(glue(".", high, low)))
print(len(glue("!", pair, "!")), len(glue("!", "😀", "!")))
