import sys

arguments = sys.argv[1:]
print("argc", len(arguments))
for index, value in enumerate(arguments):
    print(index, len(value), ascii(value))
if arguments and arguments[0] == "--exit":
    print("exiting", int(arguments[1]))
    sys.exit(int(arguments[1]))
