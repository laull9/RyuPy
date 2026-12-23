events=[]
def observe():
    try:
        events.append(type(Future).__name__)
    except NameError:
        events.append("unbound")
    except (TypeError,AttributeError,NotImplementedError) as error:
        events.append(type(error).__name__)
    return 7
class Future:
    value=observe()
print("during",events,Future.value)
observe()
print("after",events)
