import hashlib,json,os,pathlib,subprocess,sys,urllib.request,zipfile,tempfile,base64,csv,io
from urllib.parse import urlparse
P=pathlib.Path
pins={
 "pyfiglet":("1.0.2","pyfiglet-1.0.2-py3-none-any.whl","889b351d79c99e50a3f619c8f8e6ffdb27fd8c939fc43ecbd7559bd57d5f93ea"),
 "certifi":("2024.8.30","certifi-2024.8.30-py3-none-any.whl","922820b53db7a7257ffbda3f597266d435245903d80737e34f8a45ff3e3230d8"),
 "tzdata":("2025.2","tzdata-2025.2-py2.py3-none-any.whl","1a403fada01ff9221ca8044d701868fa132215d84beb92242d9acd2147f667a8")}
exe=P("target/release/wheel-provenance-preflight").absolute()
H=lambda b:hashlib.sha256(b).hexdigest()
def run(p,hash,accepted):
    r=subprocess.run([exe,p,hash],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=25)
    print(p.name,r.returncode,r.stdout.decode(),r.stderr.decode(),flush=True)
    assert (r.returncode==0)==accepted
with tempfile.TemporaryDirectory() as tmp:
    tmp=P(tmp)
    for name,(version,filename,digest) in pins.items():
        with urllib.request.urlopen(f'https://pypi.org/pypi/{name}/{version}/json',timeout=40) as r:json_release=json.load(r)
        a,=[a for a in json_release["urls"] if a["filename"]==filename]
        assert urlparse(a["url"]).hostname=="files.pythonhosted.org" and a["digests"]["sha256"]==digest
        with urllib.request.urlopen(a["url"],timeout=40) as r:raw=r.read(16*1024*1024+1)
        assert H(raw)==digest
        path=tmp/filename;path.write_bytes(raw);run(path,digest,True)
        run(path,'0'*64,False)
        # Ordinary broken footer / trailing bytes are refused even with the newly computed checksum.
        for suffix,data in [('truncated',raw[:-1]),('trailing',raw+b'control')]:
            bad=tmp/(name+'-'+suffix+'.whl');bad.write_bytes(data);run(bad,H(data),False)
    record_name='sample-1.0.dist-info/RECORD'
    data={'sample/__init__.py':b'', 'sample/data':b'benign text', 'sample-1.0.dist-info/WHEEL':b'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n','sample-1.0.dist-info/METADATA':b'Name: sample\nVersion: 1.0\n'}
    buf=io.StringIO(newline='');w=csv.writer(buf,lineterminator='\n')
    for key,val in sorted(data.items()):w.writerow([key,'sha256='+base64.urlsafe_b64encode(hashlib.sha256(val).digest()).rstrip(b'=').decode(),len(val)])
    w.writerow([record_name,'','']);data[record_name]=buf.getvalue().encode()
    def fixture(label,payload,accepted,comment=b''):
        p=tmp/(label+'.whl')
        with zipfile.ZipFile(p,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for n,v in payload.items():z.writestr(n,v)
            z.comment=comment
        run(p,H(p.read_bytes()),accepted)
    fixture('ordinary',data,True)
    fixture('changed',dict(data,**{'sample/data':b'changed text'}),False)
    fixture('unlisted',dict(data,**{'sample/other':b'control'}),False)
    fixture('comment',data,False,comment=b'control')
