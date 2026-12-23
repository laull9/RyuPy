import builtins as native
from builtins import compile as freeze
from builtins import exec as publish
def prepare(flag):
    return freeze("value=quantity*unit\ndef total(n):\n    return price+n" if flag else "value=0","order-rule.py","exec")
def prepare_sensor():
    return native.compile("signal * gain + offset","sensor-rule.py","eval")
def initialize(g,l):
    publish("base=quantity+2",g,l)
