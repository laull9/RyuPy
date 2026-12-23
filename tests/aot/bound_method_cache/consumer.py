"""相同的调用点多次调用原版排序索引的 bisect_left，不允许改绑到暴露 API 的代理实例。"""
from sortedcontainers import SortedList

class Query: pass
db=SortedList([2, 3, 3, 7, 9])
Query.rank=db.bisect_left
def rank(query, sample):
    try: return query.rank(sample)
    except AttributeError: return "wrong-owner"
qa,qb=Query(),Query()
print("query", [rank(q,n) for q,n in ((qa,3),(qb,7),(qa,6),(qb,1))])
db.add(1)
print("after insert", [rank(q,n) for q,n in ((qa,3),(qb,7),(qa,6))])
