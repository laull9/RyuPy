events=[]
class Other:
    def __gt__(self,other):
        events.append("gt")
        return "right gt"
    def __ge__(self,other):
        events.append("ge")
        return "right ge"
    def __lt__(self,other):
        events.append("lt")
        return "right lt"
    def __le__(self,other):
        events.append("le")
        return "right le"
obj=Other()
print({1}<obj,{1}<=obj,{1}>obj,{1}>=obj,events)
for x in ([1], "hello", 2):
    try: print({1}<=x)
    except TypeError as error: print(str(error))
