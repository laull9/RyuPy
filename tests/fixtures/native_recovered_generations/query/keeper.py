old=None
attempt=0
def finish():
    global attempt
    prior=attempt
    attempt=prior+1
    if prior==0:
        raise ValueError("indirect")
