# 同一可变默认值与实参列表跨多次解析仍可观察，转换失败不能追加半个值。
import optparse

p = optparse.OptionParser(prog='actions', add_help_option=False)
base = []
marker = []
p.add_option('-i', '--item', action='append', type='int', default=base)
p.add_option('-s', action='store_const', dest='item', const=marker)
p.add_option('-n', action='store_const', dest='item')
p.add_option('-q', '--quiet', action='store_const', dest='level', const=60, default=50)
p.add_option('-v', action='store_const', dest='level', const=30)

first, rest = p.parse_args(['-qvi0x10', 'left', '--it=-2'])
second, _ = p.parse_args(['-i3'])
print('shared', first.item is base, second.item is first.item, base, first.level, second.level, rest)
given = optparse.Values()
third, rest = p.parse_args(['-si4', '--', '-q'], values=given)
print('const', third is given, third.item is marker, marker, rest)
fresh, _ = p.parse_args(['-ni5'])
print('fresh', fresh.item, fresh.item is marker, base)

for argv in (['-i6', '--item=oops', 'tail'], ['--quiet=1', 'tail'], ['-i']):
    try:
        p.parse_args(argv)
    except SystemExit as error:
        print('error', error.code, p.values.item is base, base, p.rargs, argv)
