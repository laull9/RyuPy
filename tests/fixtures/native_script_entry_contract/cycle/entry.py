import sys
def namespace():
    return globals()
started = 19
import observer
finished = 27
print(observer.seen, observer.ready, observer.owner is namespace(), observer.owner["finished"])
