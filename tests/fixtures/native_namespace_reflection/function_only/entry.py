from subject import read as callback
import operator
print("function",callback.__globals__ is operator.attrgetter("__globals__")(callback))
dictionary=callback.__globals__
dictionary["value"]=29
print("updated",callback())
import subject as owner
key="__dict__"
print("owner",getattr(owner,key) is dictionary)
