import sys
try:
 import elm
except AttributeError as e:
 print(type(e).__name__, 'elm' in sys.modules)
p=sys.modules['elm.prefix']
catalog=sys.modules['elm.catalog']
late=sys.modules['elm.late']
print(p.prior is catalog.keep,p.zero is None)
catalog.keep=[23]
late.missing=None
import elm
print(elm.saved is elm.spare,elm.saved is catalog.keep,elm.early is p.prior,elm.saved is elm.early)
print(elm.last is elm.later,elm.last is late.ready,elm.saved,elm.early)
