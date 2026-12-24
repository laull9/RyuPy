import grove,sys
try: import reader
except ModuleNotFoundError: print('missing','grove.leaf' in sys.modules,'reader' in sys.modules,hasattr(grove,'leaf'))
