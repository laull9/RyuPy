base=1
try:
 alpha=2
 raise ValueError('x')
except ValueError:
 print('caught',alpha)
 alpha=2
 beta=3
end=4
