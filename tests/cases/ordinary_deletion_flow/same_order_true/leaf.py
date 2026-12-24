from state import flag as _flag
alpha=['first']
beta=['second']
if _flag:
 del alpha
 alpha=['left']
else:
 del alpha
 alpha=['right']
print('leaf',alpha)
