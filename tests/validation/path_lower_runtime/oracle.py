import hashlib,struct,sys,unicodedata
assert sys.version_info[:3]==(3,12,13) and unicodedata.unidata_version=='15.0.0'
h=hashlib.sha256()
for cp in range(0x110000):
    ch=chr(cp)
    for sample in (ch,ch+'Σ','A'+ch+'Σ','AΣ'+ch,'AΣ'+ch+'A'):
        value=sample.lower()
        h.update(struct.pack('<I',len(value)))
        h.update(value.encode('utf-32-le','surrogatepass'))
print(h.hexdigest())
