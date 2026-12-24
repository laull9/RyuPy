def check(label,call):
    try:
        call()
    except (TypeError,AttributeError,ValueError,OverflowError) as e:
        print(label,type(e).__name__)
def wrong():
    return int.as_integer_ratio(1.25)
def extra():
    return float.as_integer_ratio(1.25,7)
def kw():
    return True.conjugate(a=3)
def none():
    return int.real.__get__(None)
def set_real():
    n=1
    n.real=3
def del_real():
    n=1
    del n.real
def set_type():
    float.real=3
def nan():
    return float("nan").as_integer_ratio()
def inf():
    return float("inf").as_integer_ratio()
check("wrong",wrong)
check("extra",extra)
check("kw",kw)
check("none",none)
check("real set",set_real)
check("real del",del_real)
check("type set",set_type)
check("nan",nan)
check("inf",inf)
