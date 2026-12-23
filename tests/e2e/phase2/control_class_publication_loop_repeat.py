events=[]
saved=[]
def observe(n):
    try:
        events.append((n,Again.value))
    except NameError:
        events.append((n,"unbound"))
    except AttributeError:
        events.append((n,"incomplete"))
    if n==1:
        raise ValueError("body")
    return n
def old_default():
    try: return Again.value
    except NameError: return -1
    except AttributeError: return -2
for i in range(3):
    try:
        class Again:
            value=observe(i)
            def read(self,old=old_default()):
                return self.value,old
        saved.append(Again)
    except ValueError as error:
        print("failure",str(error),Again is saved[0])
print("events",events)
print("objects",len(saved),saved[0] is not saved[1],Again is saved[1])
print("methods",saved[0]().read(),saved[1]().read())
