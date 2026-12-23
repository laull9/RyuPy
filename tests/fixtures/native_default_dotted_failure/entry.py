import sys,orbit.tools.ready
holder=sys.modules['orbit.tools']
class Public:
 @property
 def ready(self):
  print('get')
  raise KeyError('from getter')
orbit.tools=Public()
x='old'
try:
 import orbit.tools.ready as x
except KeyError:
 print('getter failed',x)
holder.ready='first'
orbit.tools=holder
x=y='old'
try:
 import orbit.tools.ready as x,orbit.tools.broken as y
except ValueError:
 print('load failed',x,y,'orbit.tools.broken' in sys.modules)
