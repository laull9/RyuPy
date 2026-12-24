import journal as _j
_j.attempt=_j.attempt+1
print('attempt',_j.attempt)
try:
 alpha=['prefix']
 if _j.attempt==1: raise TypeError('retry')
 beta=['ok']
except ValueError:
 alpha=['other']
 beta=['other']
