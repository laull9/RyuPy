def check(label,action):
    try:
        print(label,action())
    except TypeError as e:
        print(label,type(e).__name__,str(e))
    except AttributeError as e:
        print(label,type(e).__name__,str(e))
    except ValueError as e:
        print(label,type(e).__name__,str(e))
    except OverflowError as e:
        print(label,type(e).__name__,str(e))
def unbound_empty():
    return int.as_integer_ratio()
def unbound_kw():
    return int.as_integer_ratio(self=1)
def wrong_first():
    return int.as_integer_ratio(1.2,2,x=1)
def wrong_extra():
    return int.as_integer_ratio(1,2)
def wrong_both():
    return int.as_integer_ratio(1,2,x=1)
def bound_extra():
    return (1).conjugate(2)
def bound_both():
    return (1).conjugate(2,x=1)
def float_extra():
    return (1.2).as_integer_ratio(2)
def float_kw():
    return (1.2).as_integer_ratio(x=1)
def bool_kw():
    return True.conjugate(x=1)
def nan_ratio():
    return float("nan").as_integer_ratio()
def inf_ratio():
    return float("-inf").as_integer_ratio()
def get_wrong():
    return int.real.__get__(1.2,float)
def get_none():
    return int.real.__get__(None)
def get_method_wrong():
    return int.conjugate.__get__(1.2,float)
def set_real():
    x=1
    x.real=3
def del_real():
    x=1
    del x.real
def set_float():
    f=1.0
    f.imag=3
def set_type():
    int.real=3
def del_type():
    del float.imag
def set_desc():
    return int.real.__set__(1,3)
def del_desc():
    return int.real.__delete__(1)
check("unbound empty",unbound_empty)
check("unbound kw",unbound_kw)
check("wrong first",wrong_first)
check("wrong extra",wrong_extra)
check("wrong both",wrong_both)
check("bound extra",bound_extra)
check("bound both",bound_both)
check("float extra",float_extra)
check("float kw",float_kw)
check("bool kw",bool_kw)
check("nan",nan_ratio)
check("inf",inf_ratio)
check("get wrong",get_wrong)
check("get none",get_none)
check("get method wrong",get_method_wrong)
check("set real",set_real)
check("del real",del_real)
check("set float",set_float)
check("set type",set_type)
check("del type",del_type)
check("set desc",set_desc)
check("del desc",del_desc)
