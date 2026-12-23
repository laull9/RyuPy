import subject as module
from subject import read as escaped
import operator
try:
    namespace=module.__dict__
    print("module",namespace is escaped.__globals__)
    namespace["value"]=11
    print("live",module.value,escaped(),namespace is operator.attrgetter("__globals__")(escaped))
    module.value=13
    print("reverse",namespace["value"])
    del module.value
    print("deleted","value" in namespace)
    namespace["value"]=17
    print("restored",escaped())
except (NotImplementedError,AttributeError) as error:
    print("blocked",type(error).__name__)
try:
    print("function",operator.attrgetter("__globals__")(escaped) is escaped.__globals__)
except NotImplementedError:
    print("function unavailable")
