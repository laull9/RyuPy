from initial import value as key
def local():
 def key(): return 23
 return key()
print('local',local(),key)
from origin import *
print('star',key,local())
