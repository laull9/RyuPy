# 实际 traceback 的行号和帧名。额外空行的变形版应只平移行号。
def deliver(value, cause):
    raise value from cause


def forward(value, cause):
    deliver(value, cause)


original = ValueError("before")
try:
    forward(original, KeyError("because"))
except ValueError as caught:
    first = caught.__traceback__
    second = first.tb_next
    last = second.tb_next
    print(first.tb_lineno, second.tb_frame.f_code.co_name, second.tb_lineno)
    print(last.tb_frame.f_code.co_name, last.tb_lineno, last.tb_next is None)
    print(caught is original, caught.__suppress_context__)
