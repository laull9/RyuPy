count=0
kept=None
def publish(value):
    global kept
    if count==0:
        kept=value
def finish():
    global count
    count=count+1
    if count==1:
        raise ValueError()
