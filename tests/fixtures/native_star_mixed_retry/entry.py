import sys
try:
    import bay
except ImportError as err:
    print(type(err).__name__, err.name)
j=sys.modules['bay.journal']
s=sys.modules['bay.source']
old=j.runs[0]
print('bay' in sys.modules, old['seen'], 'later' in old, 'end' in old, 'bay.view' in sys.modules)
s.first=19
s.missing=None
import bay
print(bay.Read().pair(),bay.end,old['seen'], bay.namespace() is j.runs[1],old is bay.__dict__, 'source' in bay.__dict__)
