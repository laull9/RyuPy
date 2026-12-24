events=[]
def observe():
    try:
        events.append(("seen",Future.value))
    except NameError:
        events.append("unbound")
    except AttributeError:
        events.append("incomplete")
    return 5
if True:
    class Future:
        value=observe()
        def read(self, before=observe()):
            return self.value,before
print("during",events,Future().read())
observe()
print("after",events)
