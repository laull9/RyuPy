"""Primitive round diagnostic; bounded finite literals generated offline from IEEE bit patterns."""
import math
import sys
sentinel = ValueError("callback sentinel")
def emit(label, value):
    print("ok", label, type(value).__name__, repr(value))
def fail(label, exc):
    print("error", label, type(exc).__name__, str(exc), "same", exc is sentinel)
def round_controls():
    for tag, x, digits in [
        ("banker-0", 0.5, 0), ("banker-1", 1.5, 0), ("negative-bank", -0.5, 0),
        ("binary-below-tie", 2.675, 2), ("negative-tie", -2.675, 2),
        ("positive-7", 0.00000001, 7), ("negative-7", -0.00000001, 7),
        ("tiny-16", 1e-17, 16), ("tiny-17", 1e-17, 17),
        ("tiny-400", 1e-100, 400), ("negative-400", 1.2, -400),
        ("negative-places-float", 12.5, -1), ("negative-places-int-even", 125, -1),
        ("negative-places-int-odd", 135, -1), ("bool", True, 2),
        ("signed-zero", -0.0, 7), ("nan-with-digits", math.nan, 7),
        ("inf-with-digits", math.inf, 7), ("nan-invalid-digits", math.nan, "bad"),
        ("invalid-digits", 1.0, "bad"), ("invalid-float-digits", 1.0, 1.5),
        ("huge-digits", 1.2, 10**400),
    ]:
        try:
            emit("round-" + tag, round(x, digits))
        except Exception as exc:
            fail("round-" + tag, exc)
    for tag, x in [("normal", 1.5), ("nan", math.nan), ("inf", math.inf)]:
        try:
            emit("round-single-" + tag, round(x))
        except Exception as exc:
            fail("round-single-" + tag, exc)


def exact(label, value, digits, omitted=False):
    try:
        result = round(value) if omitted else round(value, digits)
        if type(result) is float and math.isfinite(result):
            print("ratio", label, type(result).__name__, repr(result), result.as_integer_ratio())
        else:
            emit(label, result)
    except Exception as exc:
        fail(label, exc)
def finite():
    values = [
        0.0, # 0
        5e-324, # 1
        1e-323, # 2
        1.5e-323, # 3
        2.225073858507201e-308, # 4
        2.2250738585072014e-308, # 5
        2.225073858507202e-308, # 6
        1.7976931348623157e+308, # 7
        1.7976931348623155e+308, # 8
        0.5, # 9
        0.49999999999999994, # 10
        0.5000000000000001, # 11
        1.5, # 12
        1.4999999999999998, # 13
        1.5000000000000002, # 14
        -0.0, # 15
        -5e-324, # 16
        -1.7976931348623157e+308, # 17
        2.675, # 18
        -2.675, # 19
        0.005, # 20
        0.015, # 21
        0.025, # 22
        0.125, # 23
        0.375, # 24
        0.625, # 25
        0.875, # 26
        -0.125, # 27
        -0.375, # 28
        1e-308, # 29
        1e-307, # 30
        1e-100, # 31
        1e-17, # 32
        1e-16, # 33
        1e+308, # 34
        1.5e+308, # 35
        -1.5e+308, # 36
        9.95, # 37
        99.5, # 38
        1e+23, # 39
        1e+24, # 40
        4503599627370495.5, # 41
        9007199254740992.0, # 42
        -9.97016485668435e+225, # 43
        4.027832527271892e-271, # 44
        8.563735969181142e+231, # 45
        -4.303073576849136e-194, # 46
        -3.819851486067614e+295, # 47
        -8.337199898354471e-162, # 48
        -8.369707174130257e+254, # 49
        -1.156180093052608e-114, # 50
        1.0097012609528403e+178, # 51
        -1.7971728233845383e+183, # 52
        -4.925292029061939e-306, # 53
        -3.061040236733328e-185, # 54
        -3.729550117143181e+123, # 55
        -3.079851390219476e+306, # 56
        2.629945153810769e+194, # 57
        8.4798910166107e-41, # 58
        -1.24251751516345e+293, # 59
        1.2384829488464026e+46, # 60
        3352434674654.553, # 61
        7.084469272543196e+111, # 62
        0.14958456541271944, # 63
        1.998581423265422e+159, # 64
        -4.0528827522721105e-190, # 65
        7.205633924160112e+90, # 66
        1.2101243236722293e-236, # 67
        -7.521263179247946e+108, # 68
        2.848460441369844e-119, # 69
        -3.7501275907966335e-80, # 70
        2.2887622800018593e-133, # 71
        -4.0578141394689264e-287, # 72
        -2.1618113499802633e-10, # 73
        -2.8986519486266784e-102, # 74
        -2.8408488331242774e-228, # 75
        1.4834303391468267e+114, # 76
        6.202591943721538e+76, # 77
        7.710136165207246e+110, # 78
        -1.8579019301988294e+55, # 79
        1.6865154729031074e-217, # 80
        -6.2017759831588356e-30, # 81
        -2.028150521992903e+256, # 82
        -2.9230759242482757e+259, # 83
        5.366691029529089e+240, # 84
        -2.9882853908481616e-41, # 85
        3.812807509354391e+120, # 86
        -1.2784811629491551e+269, # 87
        2.12597193584711e-58, # 88
        2.6100895473786237e-262, # 89
        4.541734437275911e-66, # 90
        4.976385660171844e+134, # 91
        -1.8528445767316953e-126, # 92
        -1.1122650925424695e+212, # 93
        1.523238776313339e+137, # 94
        6.579320556104811e+254, # 95
        -3.0633787504079725e-57, # 96
        -6.289044692288354e-308, # 97
        6.159038302446957e+285, # 98
        -7.849724942657762e+26, # 99
    ]
    for i in range(len(values)):
        for d in (-309,-308,-307,-30,-15,-1,0,1,2,7,15,16,17,100,323,324):
            exact(str(i)+"-"+str(d), values[i], d)
        exact(str(i)+"-single", values[i], None, True)
        exact(str(i)+"-none", values[i], None)
def primitives():
    values = [True,False,0,1,-1,5,-5,15,-15,25,-25,125,135,-125,-135,2**200,-2**200,10**70+5*10**40,10**70+15*10**40]
    for i in range(len(values)):
        for d in (-100,-40,-1,0,1,10,10**100,True,False,None):
            exact("int-"+str(i)+"-"+str(d), values[i], d)
        exact("int-"+str(i)+"-single", values[i], None, True)
    for i, x in enumerate((0.0,-0.0,1.25,-1.25,math.inf,-math.inf,math.nan)):
        for j,d in enumerate((None,True,False,10**100,-10**100,"bad",1.5,[],{},1+2j)):
            exact("special-"+str(i)+"-"+str(j), x, d)
    for i,d in enumerate(("bad",1.5,[],{},1+2j)):
        exact("int-invalid-"+str(i), 125,d)
def controls():
    for i,x in enumerate((0.0,1.25,-2.675,1e100,1e-100)):
        emit("math-"+str(i), math.floor(x))
        emit("abs-"+str(i), abs(x))
        emit("format-"+str(i), format(x, ".2f"))
        emit("ratio-"+str(i), x.as_integer_ratio())
    emit("int-wide", (2**200+1)//3)
    emit("int-bool", int(True))
group=sys.argv[1]
if group=="prior":
    round_controls()
elif group=="finite":
    finite()
elif group=="primitives":
    primitives()
elif group=="controls":
    controls()
else:
    raise ValueError("unknown group")
print("finished", group)
