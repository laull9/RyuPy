from shapes import Plain,Cache,Other,Join
a=Join()
c=Cache()
first=a.value
saved=a.read
descriptor=Cache.value
print("cache",first,a.value is first,c.value,a.value is not c.value,Join.__mro__==(Join,Cache,Other,Plain,object))
print("dict",a.__dict__["value"] is first,c.__dict__["value"] is c.value)
