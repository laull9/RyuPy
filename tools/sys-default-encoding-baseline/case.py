if CASE == "values":
    import sys
    from sys import getdefaultencoding as imported
    saved=sys.getdefaultencoding
    print("identity",saved is imported,saved is sys.getdefaultencoding)
    print("value",saved(),imported(),sys.getdefaultencoding(),type(saved()).__name__)
    sys.getdefaultencoding=lambda:"rebound"
    print("rebound",sys.getdefaultencoding(),saved(),imported(),sys.getdefaultencoding is saved)
    sys.getdefaultencoding=saved
    print("restore",sys.getdefaultencoding is saved,sys.getdefaultencoding())
elif CASE == "metadata":
    import sys
    f=sys.getdefaultencoding
    print("type",type(f).__name__,f.__name__,f.__qualname__,f.__module__)
    print("self",f.__self__ is sys)
    print("repr",repr(f))
elif CASE == "errors":
    import sys
    f=sys.getdefaultencoding
    try:
        f(1)
    except TypeError as e:
        print("positional",type(e).__name__,str(e))
    try:
        f(encoding="ascii")
    except TypeError as e:
        print("keyword",type(e).__name__,str(e))
    try:
        f(1,2)
    except TypeError as e:
        print("two",type(e).__name__,str(e))
elif CASE == "old_guards":
    import sys
    from sys import getrecursionlimit as imported
    old=sys.getrecursionlimit
    print("old",old(),old is imported,old is sys.getrecursionlimit)
    print("streams",sys.stdout is sys.__stdout__,sys.stderr is sys.__stderr__,sys.stdin is sys.__stdin__)
    sys.getrecursionlimit=lambda:7
    print("rebind",sys.getrecursionlimit(),old(),imported())
    sys.getrecursionlimit=old
    print("restored",sys.getrecursionlimit is old)
    print("write",sys.stdout.write("stdout receipt\n"))
    sys.stderr.write("stderr receipt\n")
elif CASE == "old_metadata":
    import sys
    f=sys.getrecursionlimit
    try:
        print("type",type(f).__name__,f.__name__,f.__qualname__,f.__module__)
    except AttributeError as e:
        print("attribute",str(e))
    try:
        print("self",f.__self__ is sys)
    except AttributeError as e:
        print("attribute",str(e))
    print("repr",repr(f))
    try:
        f(1)
    except TypeError as e:
        print("positional",type(e).__name__,str(e))
    try:
        f(foo=1)
    except TypeError as e:
        print("keyword",type(e).__name__,str(e))
