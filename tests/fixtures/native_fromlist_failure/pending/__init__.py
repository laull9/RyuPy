def live():
    return globals()
try:
    from pending import absent
except ImportError as error:
    message = str(error).replace(__file__, 'ORIGIN')
    print('cycle', message, error.name, error.path == __file__, __spec__._initializing)
