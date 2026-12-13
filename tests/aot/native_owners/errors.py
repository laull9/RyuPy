# 参数形态、错误接收者及完整的拒绝次序。
from datetime import date as A, datetime as B

d = A(2024, 1, 2)
t = B(2024, 1, 2, 3)
for action in (lambda: B.isoformat(d), lambda: B.isoformat.__get__(d, A), lambda: A.year.__get__(object()), lambda: B.hour.__get__(d), lambda: A.year.__get__(None, None), lambda: A.weekday(), lambda: A.isoformat(t, " "), lambda: B.fromordinal(n=1), lambda: B.fromordinal(1.5), lambda: A.fromordinal(0), lambda: A.fromordinal(3652060), lambda: B.fromordinal(4294967296), lambda: B.hour.__delete__(d), lambda: A.year.__set__(t, 1), lambda: A.year.__delete__(d)):
    try:
        action()
        print("unexpected")
    except TypeError:
        print("TypeError")
    except ValueError:
        print("ValueError")
    except AttributeError:
        print("AttributeError")
    except OverflowError:
        print("OverflowError")
