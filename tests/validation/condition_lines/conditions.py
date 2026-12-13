# 真实短路求值位置由当前操作数决定，不能按语句首行统一加一。
seen = []


def gate(tag, result, error, stop):
    seen.append(tag)
    if tag == stop:
        raise error
    return result


def single(stop, error):
    if (
        gate("single", False, error, stop)
    ):
        return "taken"
    return "miss"


def same(stop, error):
    if gate("left", True, error, stop) and gate("right", False, error, stop):
        return "taken"
    return "miss"


def branch(stop, error):
    if gate("skip", stop == "pass", error, stop):
        return "early"
    elif gate("first", True, error, stop) and not (
        # 保留一个空行以区分固定偏移和源码位置。

        gate("middle", True, error, stop) and
        gate("last", False, error, stop)
    ):
        return "taken"
    return "miss"


def mixed(stop, error):
    if gate("a", stop == "early", error, stop) or (
        gate("b", stop != "late" and stop != "d", error, stop)
        and gate("c", True, error, stop)
    ) or gate("d", False, error, stop):
        return "taken"
    return "miss"


def operand(stop, error):
    if (stop != "skip"
            and 7 // stop
            and [True][stop]):
        return "taken"
    return "miss"


def after(stop, error):
    if (stop == "go" and
            gate("not reached", False, error, "not reached")):
        return "bad"
    raise error


def nested(stop, error):
    if gate("open", stop != "omit", error, stop) and not (
        stop is not None and gate("nested", True, error, "nested")
    ):
        return "taken"
    return "miss"


def exit_branch(stop, error):
    if (
        gate("which", stop == "body", error, stop)
    ):
        raise error
    else:
        raise error


def check(func, stop):
    seen.clear()
    error = RuntimeError("original")
    try:
        status = func(stop, error)
    except Exception as caught:
        start = caught.__traceback__.tb_next
        print(stop, seen, start.tb_frame.f_code.co_name, start.tb_lineno, caught is error)
        if start.tb_next is not None:
            print(start.tb_next.tb_frame.f_code.co_name, start.tb_next.tb_lineno)
    else:
        print(stop, seen, status, error.__traceback__ is None)


check(single, "single")
check(single, "skip")
check(same, "left")
check(same, "right")
check(branch, "pass")
check(branch, "skip")
check(branch, "first")
check(branch, "middle")
check(branch, "last")
check(branch, "none")
check(mixed, "early")
check(mixed, "a")
check(mixed, "b")
check(mixed, "c")
check(mixed, "d")
check(mixed, "late")
check(mixed, "none")
check(operand, 0)
check(operand, 1)
check(operand, "skip")
check(after, "stop")
check(nested, "nested")
check(nested, "omit")
check(exit_branch, "body")
check(exit_branch, "else")


def history(error):
    try:
        raise error
    except RuntimeError as first:
        saved = first.__traceback__
    try:
        if True and (
            gate("again", False, error, "again")
        ):
            return
    except RuntimeError as current:
        top = current.__traceback__
        print(current is error, top.tb_lineno, top.tb_next.tb_lineno, top.tb_next.tb_next is saved)
        print(saved.tb_lineno, saved.tb_next is None)


history(RuntimeError("again"))
