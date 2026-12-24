import traceback
def native_rows(tb):
    result=[]
    while tb is not None:
        result.append((tb.tb_frame.f_code.co_name,tb.tb_lineno))
        tb=tb.tb_next
    return result
def text_rows(text):
    result=[]
    for line in text.split("\n"):
        if line.startswith("  File "):
            parts=line.split(", in ")
            before=parts[0].split(", line ")
            result.append((parts[1],int(before[1])))
    return result
class Writer:
    def __init__(self):
        self.parts=[]
    def write(self,value):
        self.parts.append(value)
class Failing:
    def __init__(self):
        self.parts=[]
    def write(self,value):
        self.parts.append(value)
        if value.startswith("  File "):
            raise RuntimeError("writer stop")
def fail():
    raise ValueError("original")
def consume():
    try:
        fail()
    except ValueError as error:
        sink=Writer()
        traceback.print_exc(file=sink)
        empty=0
        full=0
        for part in sink.parts:
            if part=="":empty+=1
            else:full+=1
        print("writer",native_rows(error.__traceback__),text_rows("".join(sink.parts)),empty==full)
        bad=Failing()
        try:
            traceback.print_exc(file=bad)
        except RuntimeError as failure:
            print("failure",str(failure),failure.__context__ is error,len(bad.parts)==3)
def outer():
    consume()
outer()
