offset=3
def score(items):
    total=offset
    for n in items:
        if n%2:
            total+=n*n
        else:
            total-=n
    return total
class Counter:
    def measure(self,items):
        return score(items)+offset
__all__=['Counter']
__all__ += ['score']
