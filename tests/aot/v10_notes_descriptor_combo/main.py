# v10 cross-protocol: actual context descriptor receives actual iterator/index error, appends its live notes.
from bisect import bisect_left
events=[]
notes={}
HAS=hasattr(BaseException,"add_note")
print("notes-api",HAS)
def add_step(label,error):
    if HAS:
        error.add_note("step:"+label)
        notes[label]=error.__notes__
class Enter:
    def __get__(self,receiver,owner):
        events.append(("enter-get",owner is Lease,receiver.label))
        return receiver.open
class Exit:
    def __get__(self,receiver,owner):
        events.append(("exit-get",owner is Lease,receiver.label))
        return receiver.finish
class Lease:
    __enter__=Enter()
    __exit__=Exit()
    def __init__(self,label,marker,cause):
        self.label=label
        self.marker=marker
        self.cause=cause
    def open(self):
        events.append(("opened",self.label))
        return self
    def finish(self,kind,error,trace):
        events.append(("exit",self.label,kind is None if error is None else kind is type(error),error is self.marker,trace is None if error is None else trace is error.__traceback__))
        if error is not None:
            print("chain",self.label,error.__cause__ is self.cause,error.__context__ is self.cause)
            if HAS:
                prior=error.__notes__
                bound=error.add_note
                print("note-owner",bound.__self__ is error)
                bound("exit:"+self.label)
                print("shared",prior is error.__notes__,prior is notes[self.label],prior)
        return False
class Next:
    def __get__(self,receiver,owner):
        events.append(("next-get",owner is Cursor,receiver.count))
        return receiver.step
class Cursor:
    __next__=Next()
    def __init__(self,marker,cause):
        self.marker=marker
        self.cause=cause
        self.count=0
    def __iter__(self):
        return self
    def step(self):
        self.count+=1
        events.append(("next",self.count))
        if self.count==1:
            return 11
        try:
            raise self.cause
        except KeyError:
            add_step("cursor",self.marker)
            raise self.marker from self.cause
class Read:
    def __get__(self,receiver,owner):
        events.append(("index-get",owner is Table))
        return receiver.read
class Table:
    __getitem__=Read()
    def __init__(self,marker):
        self.marker=marker
        self.values=[1,3,5]
    def __len__(self):
        return len(self.values)
    def read(self,key):
        events.append(("index",key))
        if self.marker is not None:
            add_step("table",self.marker)
            raise self.marker
        return self.values[key]
def escaped(label,error,marker,cause):
    print("escaped",label,error is marker,error.__cause__ is cause,error.__context__ is cause,error.__traceback__ is not None)
    if HAS:
        previous=error.__notes__
        BaseException.add_note(error,"caught:"+label)
        print("final",previous is notes[label],previous is error.__notes__,previous)
    else:
        print("no-api",hasattr(error,"__notes__"))
cursor_error=RuntimeError("cursor")
cause=KeyError("cause")
try:
    with Lease("cursor",cursor_error,cause) as lease:
        list(Cursor(cursor_error,cause))
except RuntimeError as err:
    escaped("cursor",err,cursor_error,cause)
print("cursor-events",events)
events.clear()
table_error=ValueError("table")
try:
    with Lease("table",table_error,None) as lease:
        bisect_left(Table(table_error),4)
except ValueError as err:
    escaped("table",err,table_error,None)
print("table-events",events)
events.clear()
with Lease("normal",None,None) as lease:
    print("normal",bisect_left(Table(None),4))
print("normal-events",events)
