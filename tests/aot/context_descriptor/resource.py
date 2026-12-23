"""真实文件 lease：descriptor 返回已绑定方法，异常退出必须关闭同一个原生文件。"""
class BaseLeaseSlot:
    def __init__(self,method): self.method=method
    def __get__(self,obj,owner):
        return getattr(obj,self.method)
class LeaseSlot(BaseLeaseSlot):pass
class FileLease:
    __enter__=LeaseSlot("acquire")
    __exit__=LeaseSlot("release")
    def __init__(self,path):self.path=path;self.exits=[]
    def acquire(self):
        self.stream=open(self.path,"w",encoding="utf-8")
        return self.stream
    def release(self,kind,value,tb):
        self.exits.append((kind is None,tb is None))
        self.stream.close()
normal=FileLease("normal.txt")
with normal as f:
    f.write("real\n")
    print(f is normal.stream,not f.closed)
print(normal.stream.closed,normal.exits)
fault=FileLease("fault.txt")
try:
    with fault as f:
        f.write("partial")
        raise ValueError("body")
except ValueError: pass
print(fault.stream.closed,fault.exits)
with open("normal.txt",encoding="utf-8") as f: print(repr(f.read()))
with open("fault.txt",encoding="utf-8") as f: print(repr(f.read()))
