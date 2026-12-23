import sys

if sys.argv[1] == 'ordinary':
    import ordinary
elif sys.argv[1] == 'display':
    import display
elif sys.argv[1] == 'writer':
    import writer
elif sys.argv[1] == 'typed_writer':
    import typed_writer
elif sys.argv[1] == 'pyparsing':
    import pyparsing
    print('property', pyparsing.version_info(3, 1, 2, 'candidate', 4).__version__)
else:
    raise ValueError('unknown case')
