count=0
saved=None
def finish():
    global count
    count=count+1
    if count==1:
        raise ValueError("first")
