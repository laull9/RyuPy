class Root:
    def defining(self):
        yield __class__
x=Root()
print("ordinary",type(x) is Root)
