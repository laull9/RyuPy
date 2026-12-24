if True:
    class Candidate:
        marker=13
def take(value: Candidate):
    return value
print("typed",take(Candidate()).marker)
