import sys
def name(frame):
    return None if frame is None else frame.f_code.co_name
def seq(fault):
    frame=sys._getframe()
    print("initial",name(frame.f_back),frame is sys._getframe())
    yield frame
    print("resume",name(frame.f_back),frame is sys._getframe())
    if fault: raise ValueError("gen failed")
    yield frame
    print("normal finish live",name(frame.f_back),frame is sys._getframe())
def first(g):
    return next(g)
def second(g):
    return next(g)
def finish(g):
    try: next(g)
    except StopIteration: print("finished")
def failer(g):
    try: next(g)
    except ValueError as error: print("failed",str(error))
def closing():
    frame=sys._getframe()
    try:
        yield frame
    finally:
        print("close live",name(frame.f_back),frame is sys._getframe())
def close(g):
    g.close()
try:
    g=seq(False)
    frame=first(g)
    print("yield1",name(frame.f_back),frame.f_lineno)
    same=second(g)
    print("yield2",same is frame,name(frame.f_back),frame.f_lineno)
    finish(g)
    print("normal escape",name(frame.f_back),frame.f_lineno)
    g=seq(True)
    bad=first(g)
    print("fault suspended",name(bad.f_back))
    failer(g)
    print("fault escape",name(bad.f_back),bad.f_lineno)
    g=closing()
    closed=first(g)
    print("close suspended",name(closed.f_back))
    close(g)
    print("close escape",name(closed.f_back),closed.f_lineno)
except (AttributeError,NotImplementedError) as error:
    print("missing",type(error).__name__,str(error))
