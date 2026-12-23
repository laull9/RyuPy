import sys
try:
    import rack
except TypeError:
    pass
left = sys.modules['rack.left']
visitor = sys.modules['rack.visitor']
visitor.holder = left.__dict__
import rack
print(rack.Widget().value(),'Widget' in left.__dict__,rack.namespace() is rack.__dict__)
