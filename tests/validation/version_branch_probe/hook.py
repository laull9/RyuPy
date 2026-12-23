import sys
def mutate(owner):
    owner.version_info=(3,10,8,"final",0)
mutate(sys)
try:
    if sys.version_info >= (3,11):
        from typing import TypeVar
        print("unexpected")
    else:
        import unavailable_auxiliary_638
except ModuleNotFoundError:
    print("rebound")
