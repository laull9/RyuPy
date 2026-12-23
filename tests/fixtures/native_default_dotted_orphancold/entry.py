import sys,counter
try: import cairn
except ValueError: pass
print(counter.attempt,'cairn' in sys.modules,'cairn.leaf' in sys.modules)
try:
 import cairn.leaf as x
 print('got',x is sys.modules['cairn.leaf'])
except Exception as e: print('failed',type(e).__name__,str(e))
if 'cairn' in sys.modules:
 print(counter.attempt,True,hasattr(sys.modules['cairn'],'leaf'))
else: print('missing root',counter.attempt)
