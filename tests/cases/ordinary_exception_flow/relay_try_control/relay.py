from first import *
import switch as _switch
try:
 _switch.attempt()
 choice=['normal']
except ValueError:
 choice=['fallback']
from second import *
