epoch=0
saved=None
def handshake():
    global epoch
    epoch=epoch+1
    if epoch==1:
        raise ValueError("transient plugin registration")
