def publish(receiver,g,l):
    return getattr(receiver(), "exec")("balance = units * rate",g,l)
def prepare(receiver,choose):
    return getattr(receiver(),"compile")("tax = price + delta" if choose() else "tax = 0","financial-rule.py","exec")
def quoted(receiver):
    return getattr(receiver(),"compile")("quantity * price","quote.py","eval")
def evaluate(receiver,code,g,l):
    return getattr(receiver(),"eval")(code,g,l)
def raw(receiver,source,g,l):
    return getattr(receiver(),"exec")(source,g,l)
def indirect(target,g,l):
    return target("again = units + 1",g,l)
def implicit(receiver):
    return getattr(receiver(),"exec")("marker=1")
