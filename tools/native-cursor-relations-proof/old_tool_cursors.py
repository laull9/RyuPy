from collections.abc import Iterable, Iterator
import itertools
def worker(x):return x+1
def predicate(x):return x!=0
def callback():return 9
values=[('enumerate',enumerate([2])),('zip',zip([1],[2])),('map',map(worker,[3])),('filter',filter(predicate,[4])),('cycle',itertools.cycle([5])),('repeat',itertools.repeat(6)),('chain',itertools.chain([7])),('count',itertools.count(8)),('islice',itertools.islice([9],1)),('callable',iter(callback,0))]
for name,cursor in values:
    actual=type(cursor)
    print(name,actual.__name__,iter(cursor) is cursor,isinstance(cursor,Iterable),issubclass(actual,Iterable),isinstance(cursor,Iterator),issubclass(actual,Iterator),next(cursor))
