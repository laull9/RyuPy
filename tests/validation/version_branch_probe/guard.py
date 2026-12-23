import sys
if sys.version_info >= (3,11):
    from typing import TypeVar
    print("version",TypeVar is not None)
else:
    import unavailable_auxiliary_638
