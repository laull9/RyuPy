import sys
import operator

def typed_floor(a: float, b: float) -> float:
    return a // b

def typed_mod(a: float, b: float) -> float:
    return a % b

def dynamic_floor(a, b):
    return a // b

def dynamic_mod(a, b):
    return a % b

def dynamic_ifloor(a, b):
    a //= b
    return a

def dynamic_imod(a, b):
    a %= b
    return a

def emit(label, fn, a, b):
    try:
        value=fn(a,b)
        print(label,"ok",type(value).__name__,repr(value))
    except Exception as exc:
        print(label,"error",type(exc).__name__,str(exc))

def float_pairs():
    return [
        ("one_tenth", 1.0, 0.1),
        ("neg_one_tenth", -1.0, 0.1),
        ("negative_divisor", 1.0, -0.1),
        ("both_negative", -1.0, -0.1),
        ("two_tenths", 2.0, 0.2),
        ("three_tenths", 3.0, 0.3),
        ("five_tenths", 5.0, 0.1),
        ("neighbor_lo", 0.9999999999999999, 0.1),
        ("neighbor_hi", 1.0000000000000002, 0.1),
        ("ordinary", 7.25, 2.5),
        ("ordinary_neg", -7.25, 2.5),
        ("integer_mod_neg", 4.0, -2.0),
        ("negative_exact_multiple", -4.0, 2.0),
        ("negative_exact_both", -4.0, -2.0),
        ("zero_pos", 0.0, 2.0),
        ("zero_neg", 0.0, -2.0),
        ("negzero_pos", -0.0, 2.0),
        ("negzero_neg", -0.0, -2.0),
        ("tiny_over_big", 5e-324, 1e308),
        ("negative_tiny_over_big", -5e-324, 1e308),
        ("tiny_negative_divisor", 5e-324, -1e308),
        ("subnormal_pair", 1e-323, 5e-324),
        ("subnormal_exact_neg", -1e-323, 5e-324),
        ("normal_subnormal", 2.2250738585072014e-308, 1e-323),
        ("max_large", 1.7976931348623157e308, 1e307),
        ("max_tiny", 1.7976931348623157e308, 1e-308),
        ("inf_finite", float('inf'), 2.0),
        ("negative_inf_finite", -float('inf'), 2.0),
        ("finite_inf", 2.0, float('inf')),
        ("negfinite_inf", -2.0, float('inf')),
        ("finite_neginf", 2.0, -float('inf')),
        ("both_inf", float('inf'), float('inf')),
        ("nan_left", float('nan'), 2.0),
        ("nan_right", 2.0, float('nan')),
        ("zero_divisor", 1.0, 0.0),
        ("negative_zero_divisor", 1.0, -0.0),
        ("nan_zero", float('nan'), 0.0),
        ("inf_zero", float('inf'), 0.0),
    ]

def mixed_pairs():
    return [
        ("int_tenth", 1, 0.1),
        ("negative_int_tenth", -1, 0.1),
        ("float_int", 4.0, -2),
        ("int_float", -4, 2.0),
        ("bool_float", True, 0.1),
        ("float_bool", -0.0, True),
        ("false_float", False, -1.0),
        ("float_false", 1.0, False),
        ("big_exact", 9007199254740992, 0.5),
        ("large_mixed_bounded", 1234567890123456, 0.01),
        ("small_int_divisor", 0.1, 2),
        ("negative_float_int", -0.1, 2),
    ]

def int_pairs():
    return [
        ("int_exact", 4, -2),
        ("int_uneven", -7, 2),
        ("int_uneven_neg", 7, -2),
        ("bools", True, True),
        ("int_big", 10**60, -7),
        ("int_zero", 1, 0),
    ]

def direct(group):
    for label,a,b in float_pairs():
        emit(label+":floor",typed_floor if group=="typed" else dynamic_floor,a,b)
        emit(label+":mod",typed_mod if group=="typed" else dynamic_mod,a,b)

def operator_group(pairs):
    for label,a,b in pairs:
        emit(label+":floor",operator.floordiv,a,b)
        emit(label+":mod",operator.mod,a,b)
        emit(label+":ifloor",operator.ifloordiv,a,b)
        emit(label+":imod",operator.imod,a,b)

def mixed_group():
    for label,a,b in mixed_pairs():
        emit(label+":floor",dynamic_floor,a,b)
        emit(label+":mod",dynamic_mod,a,b)
        emit(label+":divmod",divmod,a,b)
    operator_group(mixed_pairs())

def controls():
    for label,a,b in int_pairs():
        emit(label+":floor",dynamic_floor,a,b)
        emit(label+":mod",dynamic_mod,a,b)
        emit(label+":divmod",divmod,a,b)

group=sys.argv[1]
if group=="typed" or group=="dynamic":
    direct(group)
elif group=="operators":
    operator_group(float_pairs())
elif group=="augmented":
    for label,a,b in float_pairs():
        emit(label+":ifloor",dynamic_ifloor,a,b)
        emit(label+":imod",dynamic_imod,a,b)
elif group=="paired":
    for label,a,b in float_pairs():
        emit(label+":divmod",divmod,a,b)
elif group=="mixed":
    mixed_group()
elif group=="controls":
    controls()
