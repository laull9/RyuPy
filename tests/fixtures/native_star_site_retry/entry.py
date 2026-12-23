import sys
import meter
try:
    import lot
except AttributeError as err:
    print(str(err))
past = meter.runs[0]
pre = sys.modules['lot.pre']
post = sys.modules['lot.post']
print('lot' in sys.modules, past['item'], past['last'], past['_other'], past['pre'] is pre, past['post'] is post)
post.__all__ = ('last', 'item')
pre.item = 52
import lot
assert lot.namespace() is lot.__dict__
print(len(meter.runs), meter.runs[1] is lot.__dict__, past is lot.__dict__)
print(lot.old, lot.item, lot.last, '_other' in lot.__dict__, 'pre' in lot.__dict__, 'post' in lot.__dict__, past['last'])
print(past["first"],lot.first, lot.marker_name, past["marker_name"], "marker" in lot.__dict__)
