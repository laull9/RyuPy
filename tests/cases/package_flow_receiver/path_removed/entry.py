import sys
try: import p
except ModuleNotFoundError as exc: print(exc.name,'p' in sys.modules,'p.initial' in sys.modules,'p.leaf' in sys.modules)
