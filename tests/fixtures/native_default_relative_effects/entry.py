import first.reader as r
import second.item
import warnings
class Parent:
    def __eq__(self, other):
        print('equal',other)
        return False
    def __ne__(self, other):
        print('not equal',other)
        return False
class Spec:
    @property
    def parent(self):
        print('read parent')
        return Parent()
with warnings.catch_warnings():
    warnings.simplefilter('error')
    for p in ('second',2,None):
        try:
            print('loaded', r.run(p,Spec()))
        except (Warning,TypeError) as e:
            print(type(e).__name__,str(e))
