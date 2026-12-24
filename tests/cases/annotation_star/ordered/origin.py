events=[]
def _note(label,value):
    events.append(label)
    return value
held=7
held: _note('held',str)
only: _note('only',int)
first: _note('first annotation',int)=_note('first rhs',3)
only=9
absent: _note('absent',float)
