import sys
try:
 import fjord
except AttributeError as e:
 print(type(e).__name__,'fjord' in sys.modules,'fjord.view' in sys.modules)
old=sys.modules['fjord.overlay']
print(old.__all__)
old.late=14
import fjord
print(fjord.record(),old is sys.modules['fjord.overlay'],hasattr(fjord,'overlay'))
