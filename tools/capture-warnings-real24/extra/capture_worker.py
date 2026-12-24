import warnings
def issue(text):
    warnings.warn(text, stacklevel=1000000)
def ordinary(text):
    warnings.warn(text)
