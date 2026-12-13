import sys
from meters.serial import process
from shared_boundary import exercise
mode = sys.argv[1]
if mode == 'luhn':
    print(process(int(sys.argv[2])))
elif mode == 'alias':
    print(exercise(int(sys.argv[2]), int(sys.argv[3])))
else:
    print('idle')
