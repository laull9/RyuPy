marker="other"
def create(prefix):
    def report(event): return marker,prefix,event
    return report
