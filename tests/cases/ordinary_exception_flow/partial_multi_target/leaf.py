_bad=[]
try:
 alpha=_bad[0]=['first']
except IndexError:
 print('prefix',alpha)
 alpha=['fallback']
 beta=2
else:
 beta=3
