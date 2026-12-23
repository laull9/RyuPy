import logbook
label="first" if logbook.tries==0 else "later"
def get():
    return label
import witness
if logbook.tries==0:
    logbook.tries=1
    raise ValueError("first-generation")
