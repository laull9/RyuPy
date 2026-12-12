# generator_dynamic/frames 的 V1 正例，额外导入并使用 ExitStack。
from contextlib import ExitStack

stack = ExitStack()
stack.close()


class Target:
    @property
    def error(self):
        raise TypeError("target failed")


def generate(target):
    try:
        yield "ready"
        raise ValueError("original")
    except target.error:
        yield "wrong"
    except TypeError:
        yield "wrong sibling"


it = generate(Target())
print(next(it))
next(it)
