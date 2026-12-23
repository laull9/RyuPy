from . import unit as scale
def count(values):
    answer=0
    for val in values:
        if val>0:
            answer+=val*scale
    return answer
class Report:
    def run(self,values):
        return count(values)
