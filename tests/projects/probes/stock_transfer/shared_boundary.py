import sys
import builtins

def exercise(width, repeat):
    shared = [i for i in range(width)]
    twin = shared
    sys._sample_alias = shared
    assert sys._sample_alias is twin
    target = sys._sample_alias
    builtins.list.__setitem__(target, 0, 900)
    assert twin[0] == 900
    total = 0
    for i in range(repeat):
        twin[0] = i
        total += builtins.list.__getitem__(target, 0)
        builtins.list.__setitem__(target, 0, i + 5)
        assert shared[0] == i + 5
    try:
        builtins.list.__setitem__(target, 0, 909)
        builtins.list.__getitem__(target, width + 1)
    except IndexError:
        assert shared[0] == 909
    else:
        raise AssertionError('missing failure')
    assert sys._sample_alias is shared and twin is shared
    return len(shared), shared[0], total
