import sys
try:
 import pier
except AttributeError as e:
 print(type(e).__name__,'pier' in sys.modules,'pier.office' in sys.modules)
old=sys.modules['pier.anchor']
provider=sys.modules['pier.parts']
print(old.n,provider.__all__)
provider.late=23
import pier
print(pier.digest(),pier.old is old,hasattr(pier,'anchor'))
print(pier.now is sys.modules['pier.crane'])
