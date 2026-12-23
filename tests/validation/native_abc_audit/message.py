from collections.abc import Sized
class Pending(Sized):
    pass
try:
    Pending()
except TypeError as e:
    print(str(e))
