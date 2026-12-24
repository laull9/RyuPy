events=[]
def target(value):
    events.append(("subject original",value))
    return ("subject original",value)
def typed(value:int)->int:
    return value+1
def direct(value):
    return target(value)
def direct_typed(value:int)->int:
    return typed(value)
