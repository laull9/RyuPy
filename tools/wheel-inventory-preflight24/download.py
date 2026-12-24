import hashlib,pathlib,sys,urllib.request
root=pathlib.Path(sys.argv[1]);root.mkdir()
for filename,digest,blake in [
('pyfiglet-1.0.2-py3-none-any.whl','889b351d79c99e50a3f619c8f8e6ffdb27fd8c939fc43ecbd7559bd57d5f93ea','1a03bef6fff907e212d67a0003f8ea4819307bba91b2856074a0763dd483ccc4'),
('tzdata-2025.2-py2.py3-none-any.whl','1a403fada01ff9221ca8044d701868fa132215d84beb92242d9acd2147f667a8','5c23c7abc0ca0a1526a0774eca151daeb8de62ec457e77262b66b359c3c7679e')]:
    with urllib.request.urlopen(f'https://files.pythonhosted.org/packages/{blake[:2]}/{blake[2:4]}/{blake[4:]}/{filename}',timeout=60) as r:raw=r.read(16*1024*1024+1)
    assert len(raw)<=16*1024*1024 and hashlib.sha256(raw).hexdigest()==digest
    (root/filename).write_bytes(raw)
