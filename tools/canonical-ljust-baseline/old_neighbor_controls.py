# Adjacent unsupported methods remain independent; no attempt to implement them.
for name in ('rjust', 'center'):
    for receiver in ('instance', 'type'):
        try:
            if receiver == 'instance':
                result = getattr('abc', name)(5, 'z')
            else:
                result = getattr(str, name)('abc', 5, 'z')
        except AttributeError as error:
            print('adjacent', name, receiver, 'missing', type(error).__name__, str(error))
        else:
            print('adjacent', name, receiver, 'value', result)
