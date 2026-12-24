"""Non-timing, fixed natural GH Archive public event data freeze.
Only numeric repository IDs are retained. Do not use another hour or fallback mirror.
"""
import gzip,hashlib,json,os,pathlib,tempfile,urllib.request,urllib.parse
URL="https://data.gharchive.org/2024-06-12-12.json.gz"
MAX_DOWNLOAD=256*1024*1024
MAX_RAW=2*1024*1024*1024
MAX_LINE=32*1024*1024
root=pathlib.Path(os.environ["GH_ARCHIVE_FREEZE_DIR"])
root.mkdir(mode=0o700,parents=True,exist_ok=False)
archive=root/"hour.json.gz"
receipt=root/"receipt";receipt.mkdir(mode=0o700)
compressed=hashlib.sha256();size=0
req=urllib.request.Request(URL,headers={"User-Agent":"RyuPy reproducible public dataset lock","Accept-Encoding":"identity"})
try:
    with urllib.request.urlopen(req,timeout=90) as response,archive.open("xb") as f:
        final=response.geturl();u=urllib.parse.urlparse(final)
        if u.scheme!="https" or u.hostname not in {"data.gharchive.org","storage.googleapis.com"}:raise RuntimeError("unexpected archive redirect")
        assert response.status==200
        while True:
            b=response.read(1024*1024)
            if not b:break
            size+=len(b)
            if size>MAX_DOWNLOAD:raise RuntimeError("archive exceeds preregistered compressed byte budget")
            compressed.update(b);f.write(b)
    assert size>0
    rows=0;raw_bytes=0;data_bytes=0;data_hash=hashlib.sha256();repos=set()
    output=receipt/"repo_ids.tsv"
    with gzip.open(archive,"rb") as stream,output.open("xb") as f:
        while True:
            line=stream.readline(MAX_LINE+1)
            if not line:break
            if not line.endswith(b"\n") or len(line)>MAX_LINE:raise RuntimeError("invalid or oversized original JSON line")
            raw_bytes+=len(line)
            if raw_bytes>MAX_RAW:raise RuntimeError("archive exceeds preregistered raw byte budget")
            event=json.loads(line)
            # No actor/payload/user names or text are accessed, emitted or retained.
            if type(event) is not dict or type(event.get("repo")) is not dict:raise RuntimeError("original event missing repo structure")
            repo_id=event["repo"].get("id")
            if type(repo_id) is not int or not 0<repo_id<2**63:raise RuntimeError("invalid original repo ID")
            del event,line
            row=(str(repo_id)+"\n").encode("ascii");f.write(row);data_hash.update(row);data_bytes+=len(row)
            rows+=1;repos.add(repo_id)
    assert rows>0 and output.stat().st_size==data_bytes
    manifest={"original_url":URL,"resolved_url":final,"archive_sha256":compressed.hexdigest(),"archive_bytes":size,"uncompressed_jsonl_bytes":raw_bytes,
              "records":rows,"distinct_repo_ids":len(repos),"projection":"one signed-64-safe positive decimal repo ID per original JSONL event, exact original event order, no skipped records, ASCII LF, no header",
              "projection_sha256":data_hash.hexdigest(),"projection_bytes":data_bytes,
              "sortedcontainers_version":"2.4.0","sortedcontainers_sdist_sha256":"25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88",
              "timing_performed":False}
    (receipt/"dataset-lock.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print("NATURAL_COMPLETE_HOUR_LOCK",json.dumps(manifest,sort_keys=True))
finally:
    archive.unlink(missing_ok=True)
    # Only the minimal numeric projection and metadata may be uploaded.
