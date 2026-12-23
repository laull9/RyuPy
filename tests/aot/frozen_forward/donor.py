def give():
    def exact(a,b,*,mode,**extra):
        return target(a,b,mode=mode,**extra)
    return exact
target=print
