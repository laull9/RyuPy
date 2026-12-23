import hub
n=1 if hub.attempt==0 else 2
def read():
    return n
import peer
if hub.attempt==0:
    hub.attempt=1
    raise ValueError()
