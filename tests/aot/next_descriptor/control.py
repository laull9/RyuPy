"""普通函数迭代器、标准容器及同步资源对照不变。"""
events=[]
class Normal:
    def __init__(self,n):self.n=n
    def __iter__(self):return self
    def __next__(self):
        if self.n==0:raise StopIteration()
        self.n-=1
        events.append(self.n)
        return self.n
n=Normal(3)
print(iter(n) is n,next(n),list(n),next(n,"done"),events)
print(list(range(6)),tuple([2,3]),list(zip([1,2],[3,4])),list(map(lambda x:x+1,[1,2])))
