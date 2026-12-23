version='active'
namespace=globals()
def root_value(): return version
def install(prefix):
    state={"count":0}
    def dispatch(event):
        state["count"]=state["count"]+1
        return version,prefix,event,state["count"]
    def peek():
        return prefix,state["count"],version
    def no_capture():
        return version
    return dispatch,peek,no_capture
