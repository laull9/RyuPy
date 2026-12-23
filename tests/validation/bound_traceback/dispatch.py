# 同一程序内分开观测属性绑定与语法直调，避免只验证手工 GetAttr。
def compare(error):
    try:
        saved = error.with_traceback
    except AttributeError:
        saved_ok = False
    else:
        saved_ok = saved(None) is error
    try:
        direct_ok = error.with_traceback(None) is error
    except AttributeError:
        direct_ok = False
    print(saved_ok, direct_ok)


compare(ValueError("leaf"))
compare(BaseException("root"))
