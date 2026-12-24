stage=0
def choose():
 print('choose',stage)
 if stage==1: raise ValueError('value')
 if stage==2: raise TypeError('type')
 return ['normal']
