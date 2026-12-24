class Holder:
    field=11
    method=12
try:
    Holder.field=int.real
except NotImplementedError:
    print("data refused",Holder.field)
else:
    try:
        print(Holder().field)
    except TypeError:
        print("data bad receiver")
try:
    Holder.method=int.as_integer_ratio
except NotImplementedError:
    print("method refused",Holder.method)
else:
    try:
        print(Holder().method())
    except TypeError:
        print("method bad receiver")
