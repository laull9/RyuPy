import grove,other,sys
sys.modules['grove']=other
try: import reader
except ModuleNotFoundError: print('wrong parent','grove.leaf' in sys.modules,'reader' in sys.modules,sys.modules['grove'] is other)
