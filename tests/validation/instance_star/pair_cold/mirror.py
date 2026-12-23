tone = 'old'
suffix = 0
def signature():
    return 2
try:
    from palette import *
except TypeError:
    partial = (tone, _saved, suffix)
