if False:
    class Skipped:
        marker=1
try:
    print("visible",Skipped.__name__)
except NameError:
    print("unpublished")
except (AttributeError,TypeError,NotImplementedError) as error:
    print("old",type(error).__name__)
