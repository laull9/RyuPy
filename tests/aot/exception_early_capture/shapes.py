# 原有 classmethod/staticmethod/普通方法，真实 owner/receiver 及后续重绑。
events=[]
class Broken(ValueError):
    @classmethod
    def action(cls, payload):
        events.append(("class", cls is Broken, payload))
        return "class"
    @staticmethod
    def check(payload):
        events.append(("static", payload))
        return "static"
    def normal(self, payload):
        events.append(("normal", self.args[0], payload))
        return "normal"

def next_method(self, payload):
    events.append(("next", self.args[0], payload))
    return "next"
obj=Broken("real")
def change_action():
    Broken.action=next_method
    events.append("action arg")
    return "x"
def change_check():
    Broken.check=next_method
    events.append("check arg")
    return "y"
print(obj.action(change_action()), obj.action("again"), events)
events.clear()
print(obj.check(change_check()), obj.check("again"), events)
events.clear()
target=obj.normal
def change_normal():
    Broken.normal=next_method
    events.append("normal arg")
    return "z"
print(target(change_normal()), obj.normal("again"), events)
