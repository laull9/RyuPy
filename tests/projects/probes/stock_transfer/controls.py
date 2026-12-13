import sys
import builtins

def verify():
    original = builtins.sum
    assert sum([2, 3]) == 5
    assert len([2, 3]) == 2
    assert original([]) == 0
    assert original([-5, 2]) == -3
    assert original([256]) == 256
    assert original([256, 1]) == 257
    assert original([500]) == 500
    assert original([True, False, 4]) == 5
    assert original([1.25, 2.25]) == 3.5
    assert original([2, 3], start=7) == 12
    assert original((2, 3)) == 5
    try:
        original([2, "wrong"])
    except TypeError:
        pass
    else:
        raise AssertionError('missing TypeError')
    builtins.sum = builtins.max
    try:
        assert sum([2, 3]) == 3
        assert original([2, 3]) == 5
    finally:
        builtins.sum = original
    shared = [1, 5]
    sys._tracked = shared
    alias = sys._tracked
    assert alias is shared
    assert original(shared) == 6
    builtins.list.__setitem__(alias, 0, 3)
    assert original(shared) == 8
    assert shared[0] == 3
    assert len(shared) == 2
    try:
        builtins.list.__setitem__(alias, 0, 10)
        builtins.list.__getitem__(alias, 99)
    except IndexError:
        assert shared[0] == 10
    else:
        raise AssertionError("missing IndexError")
    return original(shared), original([4, 9])
print(verify())
