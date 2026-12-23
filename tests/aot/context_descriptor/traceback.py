"""实际资源异常、真实 traceback 身份与链、正常空参数。"""
events=[]
remember=[]
class Gate:
    def __init__(self,name,mode=None):
        self.name=name;self.mode=mode
    def __enter__(self):
        events.append(("enter",self.name))
        return self
    def __exit__(self,kind,value,tb):
        rows=[]
        node=tb
        while node is not None:
            rows.append((node.tb_frame.f_code.co_name,node.tb_lineno))
            node=node.tb_next
        events.append(("exit",self.name,kind is type(value) if kind else True,tb is value.__traceback__ if kind else tb is None,rows))
        remember.append(tb)
        if self.mode=="replace":raise LookupError("replace")
        if self.mode=="reraise":raise
        return self.mode=="suppress"
def leaf():
    raise ValueError("old")
with Gate("normal"): pass
try:
    with Gate("outer"),Gate("inner"):
        leaf()
except ValueError as e:
    print("catch",e.__traceback__ is remember[-1],remember[-1] is remember[-2])
print(events)
events.clear()
with Gate("suppressed","suppress"):
    leaf()
print("suppress",events)
events.clear()
try:
    with Gate("replace","replace"):
        leaf()
except LookupError as e:
    print("replacement",type(e.__context__).__name__,e.__context__.__traceback__ is remember[-1],events)
events.clear()
try:
    with Gate("reraise","reraise"):
        leaf()
except ValueError as e:
    print("reraise",e.__traceback__ is remember[-1],events)
