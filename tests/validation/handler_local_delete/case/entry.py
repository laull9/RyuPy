import ledger
try:
    import subject
except KeyError as error:
    print('first', error.args[0], error.__context__ is ledger.initial)

import subject
import subject as same
print('cached', subject is same, ledger.events)
token = ['value']
print('rebound', subject.process('bind', TypeError('hit'), {'value': token}) is token)
for mode in ('empty', 'read', 'repeat', 'alias', 'mapping', 'again', 'wrong', 'loop'):
    if mode == 'wrong':
        problem = ValueError('wrong')
    else:
        problem = TypeError('match')
    try:
        if mode == 'loop':
            subject.loop(problem)
        else:
            subject.process(mode, problem, {})
        print(mode, 'did not throw')
    except Exception as error:
        print(mode, type(error).__name__, error is problem, error.__context__ is problem)
print(subject.tb, subject.te)
print(ledger.events)
