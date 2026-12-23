try:
    if True:
        class Cell:
            def owner(self):
                return __class__
    print("class cell",Cell().owner() is Cell)
except (NotImplementedError,NameError,AttributeError) as error:
    print("class cell old",type(error).__name__,str(error))
