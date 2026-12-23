# 原生字符串编码：即时与两个 CPython 比较；不载入第三方库或外部错误处理器。
def compare(s, codec, policy):
    saved = s.encode
    try:
        a = s.encode(codec, policy)
    except UnicodeEncodeError as error:
        print('bad', error.encoding, error.object is s, error.object is error.args[1],
              error.start, error.end, error.reason, str(error))
        return
    except LookupError as error:
        print('unknown', str(error))
        return
    b = saved(codec, errors=policy)
    c = s.encode(errors=policy, encoding=codec)
    d = str.encode(s, codec, policy)
    e = str.encode(s, encoding=codec, errors=policy)
    assert a == b == c == d == e
    print('ok', a.hex())

for text in ('', 'a\0z', '<p>é漢🙂</p>', 'ĀĦ—−™€Ａ', '🙂', '\ud83d\ude42', 'a🙂\ud800\udfffX', '\ud800Z\udfff'):
    print('case', len(text))
    for encoding in ('ascii', 'latin-1', 'utf-8'):
        for errors in ('strict', 'ignore', 'replace', 'xmlcharrefreplace', 'missing_handler'):
            compare(text, encoding, errors)

class Text(str):
    pass

class Changed(Text):
    def encode(self, encoding, errors):
        return b'custom'

item = Text('字🙂')
print('saved', item.encode.__self__ is item, item.encode('ascii', 'replace'))
try:
    item.encode('latin-1')
except UnicodeEncodeError as exc:
    print('receiver', exc.object is item, exc.args[1] is item, exc.start, exc.end)
changed = Changed('字🙂')
print('override', changed.encode('ascii', 'replace'), str.encode(changed, 'ascii', 'replace'))
print('default', 'é🙂'.encode().hex(), 'é'.encode(errors='missing_handler').hex())

def mark(value):
    print('argument', value)
    return value

s = 'é'
bound = s.encode
try:
    s.encode(mark('ascii'), mark('ignore'), mark(3))
except TypeError as exc:
    print('arity', str(exc))
try:
    bound('ascii', 'ignore', 3)
except TypeError as exc:
    print('bound-arity', str(exc))
try:
    str.encode(s, 'ascii', 'ignore', 3)
except TypeError as exc:
    print('root-arity', str(exc))
try:
    s.encode(None, encoding='ascii')
except TypeError as exc:
    print('duplicate', str(exc))
try:
    s.encode('unknown', None)
except TypeError as exc:
    print('type-first', str(exc))
try:
    s.encode('utf8', 'bad\0handler')
except ValueError as exc:
    print('nul', str(exc))
try:
    s.encode('ascii', errors='strict', **{'errors': 'replace'})
except TypeError as exc:
    print('double', str(exc))
print('encoding.protocol.complete')
