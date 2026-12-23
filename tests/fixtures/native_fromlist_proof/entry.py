import origin
print(origin.unknown())
try:
    origin.occupied()
except ImportError:
    print('regular CP absence')
except NotImplementedError:
    print('no compiled absence proof')
