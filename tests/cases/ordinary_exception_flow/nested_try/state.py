def first():
 print('inner raises')
 raise ValueError('inner')
def second():
 print('outer raises')
 raise TypeError('outer')
