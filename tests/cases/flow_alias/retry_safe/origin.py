import journal
import other as provider
absent:int
journal.attempt=journal.attempt+1
def _test():
    if journal.attempt==1: raise ValueError('retry')
_test()
