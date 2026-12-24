import journal
journal.attempts=journal.attempts+1
def _record(tag,value):
    journal.marks.append((journal.attempts,tag))
    return value
value: _record('annotation',int)=_record('rhs',journal.attempts)
withheld: int
def _fail():
    if journal.attempts==1:
        raise ValueError('failed initialization')
_fail()
final=9
