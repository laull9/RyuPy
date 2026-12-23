from dispatch import template, a, b
src="def project(user, path, count, *, mode, **extra):\n    return handler(user, path, count, mode=mode, **extra)\n"
env={}
f=template(src,"one",env)
try:
    f(1,2,3,mode=None)
except NameError as e:
    print(str(e))
env["handler"]=a
print(f(1,2,3,mode=None))
env["handler"]=b
print(f(2,3,4,mode=None,a=4,b=2))
g=template(src,"two",{"handler":a})
print(f.__code__ is g.__code__,f.__code__.co_filename,g.__code__.co_filename)
