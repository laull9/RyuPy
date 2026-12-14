from abc import ABCMeta
try:
    T = ABCMeta("Dynamic", (), {})
    print(type(T) is ABCMeta)
except NotImplementedError as e:
    print("held", str(e))
