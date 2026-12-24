stage=0
def first():
 print('first')
 if stage==1: raise ValueError('early')
 return ['normal-a']
def second():
 print('second')
 if stage==2: raise ValueError('late')
 return ['normal-b']
