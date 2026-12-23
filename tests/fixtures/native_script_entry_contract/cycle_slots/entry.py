import sys
started = 19
import observer
finished = 27
print(observer.seen, observer.ready, observer.parent is sys.modules["__main__"], observer.parent.finished)
