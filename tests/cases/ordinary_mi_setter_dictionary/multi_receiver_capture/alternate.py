class Reset:
    def __set__(self,receiver,value):
        receiver.raw=value+1000
