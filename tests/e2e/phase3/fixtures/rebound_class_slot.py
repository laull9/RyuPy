class Before:
    pass

class After:
    pass

def current():
    return Before

old = Before
Before = After
