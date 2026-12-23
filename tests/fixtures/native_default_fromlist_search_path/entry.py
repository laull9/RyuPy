import haven,sys
haven.__path__.clear()
first=unit='sentinel'
try:
 from haven import token as first, unit as unit
except ImportError:
 print('absent',first,unit,'haven.unit' in sys.modules)
else:
 print('loaded',first,unit is sys.modules['haven.unit'])
