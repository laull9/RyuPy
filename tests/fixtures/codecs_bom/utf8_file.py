# 独立普通二进制文件上的编码协议；不使用 stdin 或 stdout.buffer。
import codecs

# 差分驱动须为每个进程设置独立的空临时工作目录。
path = "样 本.txt"
def save(data, mode="wb"):
    with open(path, mode) as f:
        f.write(data)

def put(data):
    save(data,"ab")

def show(tag, f, size):
    try:
        result = f.read(size)
        print(tag, repr(result), f.tell())
    except UnicodeDecodeError as e:
        print(tag,e.args,e.object is e.args[1],e.start,e.end,e.reason,str(e),f.tell())

save(b'A\xe2\x82', 'xb')
with codecs.open(path, encoding='utf-8') as f:
    print('stream',type(f).__name__,type(f.stream).__name__,f.mode,f.encoding,f.errors)
    show('part',f,1)
    show('tail',f,1)
    print('flush',f.flush(),f.read(0),f.tell())
    put(b'X')
    show('bad',f,-1)
    put(b'\xacB')
    show('recover',f,1)
    print('end',repr(f.read()))
print('closed',f.closed,repr(f.read(0)),f.close())
try:
    f.read(1)
except ValueError:
    print('closed read')
try:
    f.flush()
except ValueError:
    print('closed flush')

save(b'\xf0\x9f\x98\x80A\xffY')
with codecs.open(path,'r','utf8') as f:
    show('prefix',f,2)
    show('again',f,2)
    show('end',f,2)

save(b'\xf0\x9f\x98\x80abcd')
with codecs.open(path,'r','utf8') as f:
    show('extra',f,2)
    show('take',f,1)
    show('last',f,1)

save(b'hello\xffab')
with codecs.open(path,'rb','UTF-8') as f:
    show('payload',f,-1)
    put(b'Z')
    show('new',f,-1)
save(b'\xed\xa0')
with codecs.open(path,'r','utf-8') as f:
    show('surrogate',f,1)
    put(b'\x80')
    show('invalid',f,1)
with codecs.open(path,'w','utf-8',errors='xmlcharrefreplace') as f:
    print('out',f.mode,f.encoding,f.errors,f.write("A\0\r\n😀\r\ud800\udc00\udfff"))
    print('flush',f.flush(),f.tell())
with open(path,'rb') as f:
    print('bytes',f.read())
with codecs.open(path,'r','utf-8') as f:
    print('text',repr(f.read()))
with codecs.open(path,'w','utf-8') as f:
    try:
        f.write("A😀\ud800\udc00")
    except UnicodeEncodeError as e:
        print('strict',e.args,e.object is e.args[1],e.start,e.end,e.reason,str(e),f.tell())
    print('recovered',f.write("好\r\n"),f.tell())
with open(path,'rb') as f:
    print('saved',f.read())
try:
    codecs.open('missing-file','r','utf-8')
except FileNotFoundError:
    print('missing')

for invalid in (b'x\xef\x80z',b'XY\xf4\x90\x80\x80',b'\xf0\x90a',b'\x80',b'\xc0\x80',b'\xc2z'):
    save(invalid)
    with codecs.open(path,encoding='utf-8') as f:
        show('domain',f,-1)
save('😀abc'.encode())
f=codecs.open(path,'r','utf8')
show('first',f,2)
f.close()
print('pending',f.read(1),f.read(0))
save(b'\xe2\x82')
with codecs.open(path,encoding='utf-8') as f:
    print('start',repr(f.read()))
    put(b'\xac')
    print('append',repr(f.read()))
save(b'a')
with codecs.open(path,encoding='utf-8') as f:
    print('bool',f.read(False),f.read(True))
    try:
        f.read(9223372036854775808)
    except OverflowError as e:
        print('big',str(e),f.tell())

save(b'\xef\xbb\xbfA\r\n')
f = codecs.open(path, encoding='utf-8')
s = f.stream
print('bom', s is f.stream, repr(f.read()), f.tell())
print('raw', s.seek(0), s.read(3), repr(f.read()))
s.close()
print('reenter', f.closed, f.__enter__() is f, repr(f.read(0)))
save('😀abc'.encode())
with codecs.open(path, encoding='utf8') as f:
    print('raw-seek', repr(f.read(2)), f.stream.seek(0), repr(f.read(1)), f.tell(), repr(f.read()))

print('codec-file.complete', True)
