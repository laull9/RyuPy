"""Exact public fixed float product gate. Original source and raw baselines; no timing or broad compatibility claim."""
import hashlib,json,os
from pathlib import Path
import re,runpy,shutil,subprocess,sys,tempfile
from contextlib import redirect_stdout
import io

ROOT=Path.cwd(); H=Path(__file__).resolve().parent
CLI,CP39,CP312,RUNTIME_SHA,OUT,GROUP=sys.argv[1:]
CLI=str(Path(CLI).resolve());OUT=Path(OUT);OUT.mkdir()
cases=json.loads((H/"cases.json").read_bytes())
old_raw={"cp39-boundary":[0,3146,0,"dfaaad959fb1fd61d7500d0559f2d636cfe6c5802050bdbc878f8b3b40eed5b0","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-boundary":[0,2993,0,"15ef44477d916713bff453552704cc2632db26db5e3d408e109e0f3def2a3719","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-boundary-pic0":[0,7387,0,"dded9d3f7d2f92a8889b1fd35461f4d0c12aa70806750f468e01eabf836f71cd","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-boundary-pic1":[0,7387,0,"dded9d3f7d2f92a8889b1fd35461f4d0c12aa70806750f468e01eabf836f71cd","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-boundary":[0,7387,0,"dded9d3f7d2f92a8889b1fd35461f4d0c12aa70806750f468e01eabf836f71cd","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-decimal":[0,171,0,"49707d6fff78ca9baef8dbb9e978e472adb41bac5300a1c8fc116246e8b1e101","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-decimal":[0,143,0,"f7756934fba875426783c1de8a3f58c400195b682b7e5045805b844a282e24c5","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-decimal-pic0":[0,773,0,"46a39ef1966678100fed034213002a256d45e784ea4a13c5fe51832749eea2bf","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-decimal-pic1":[0,773,0,"46a39ef1966678100fed034213002a256d45e784ea4a13c5fe51832749eea2bf","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-decimal":[0,773,0,"46a39ef1966678100fed034213002a256d45e784ea4a13c5fe51832749eea2bf","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-identity_dynamic":[0,189,0,"2821537c01f5894ec67efdba098e516d174a13e0c138e691244b12d5c4b21b80","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-identity_dynamic":[0,189,0,"2821537c01f5894ec67efdba098e516d174a13e0c138e691244b12d5c4b21b80","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-identity_dynamic-pic0":[1,155,150,"169a967b0e35da4789199bfa49913c2650bb564f77802666021902b80eb9e203","1711d1a77f434e08bfc16a310960d2c96fc8aaab61656b9f720a8b2e317dd054"],"jit-identity_dynamic-pic1":[1,155,150,"169a967b0e35da4789199bfa49913c2650bb564f77802666021902b80eb9e203","1711d1a77f434e08bfc16a310960d2c96fc8aaab61656b9f720a8b2e317dd054"],"moved-identity_dynamic":[1,155,150,"169a967b0e35da4789199bfa49913c2650bb564f77802666021902b80eb9e203","1711d1a77f434e08bfc16a310960d2c96fc8aaab61656b9f720a8b2e317dd054"],"cp39-fixed_numeric":[0,13314,0,"197a1ce8c7d3bccfa1eac3d46903933a7c14f2092bc2e3f084f8d8b21d436cb3","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-fixed_numeric":[0,13314,0,"197a1ce8c7d3bccfa1eac3d46903933a7c14f2092bc2e3f084f8d8b21d436cb3","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-fixed_numeric-pic0":[0,16372,0,"58ed05c236c518ec2f44017fe25ee3954d9dd85e368534aca7d9e7f07579d881","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-fixed_numeric-pic1":[0,16372,0,"58ed05c236c518ec2f44017fe25ee3954d9dd85e368534aca7d9e7f07579d881","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-fixed_numeric":[0,16372,0,"58ed05c236c518ec2f44017fe25ee3954d9dd85e368534aca7d9e7f07579d881","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-fixed_padding":[0,5499,0,"4d870327e77609512a3f83f6a442dca6b1c4efbdeae365162dcab9f51ca98ded","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-fixed_padding":[0,5499,0,"4d870327e77609512a3f83f6a442dca6b1c4efbdeae365162dcab9f51ca98ded","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-fixed_padding-pic0":[0,6871,0,"72aa88bc30713248dc0068beb451e461a2872ecc1bf2118f69a98ec12a81f36b","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-fixed_padding-pic1":[0,6871,0,"72aa88bc30713248dc0068beb451e461a2872ecc1bf2118f69a98ec12a81f36b","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-fixed_padding":[0,6871,0,"72aa88bc30713248dc0068beb451e461a2872ecc1bf2118f69a98ec12a81f36b","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-template_binding":[0,34,0,"a66a8793d4429c0cb21c9486c24c7709eeadb7fc10cada86a70574ef53de95e1","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-template_binding":[0,34,0,"a66a8793d4429c0cb21c9486c24c7709eeadb7fc10cada86a70574ef53de95e1","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-template_binding-pic0":[0,34,0,"a66a8793d4429c0cb21c9486c24c7709eeadb7fc10cada86a70574ef53de95e1","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-template_binding-pic1":[0,34,0,"a66a8793d4429c0cb21c9486c24c7709eeadb7fc10cada86a70574ef53de95e1","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-template_binding":[0,34,0,"a66a8793d4429c0cb21c9486c24c7709eeadb7fc10cada86a70574ef53de95e1","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-template_fixed":[0,449,0,"eb051558a35696e443cd50f383c3a30dbdc44a1fa21ca94951ab8d63410c4831","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-template_fixed":[0,449,0,"eb051558a35696e443cd50f383c3a30dbdc44a1fa21ca94951ab8d63410c4831","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-template_fixed-pic0":[0,352,0,"c371a67cd729abede0e3df2a89e899e08a15450e262a0844987e467ed4d483fb","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-template_fixed-pic1":[0,352,0,"c371a67cd729abede0e3df2a89e899e08a15450e262a0844987e467ed4d483fb","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-template_fixed":[0,352,0,"c371a67cd729abede0e3df2a89e899e08a15450e262a0844987e467ed4d483fb","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-callback":[0,151,0,"7c281c763f07a43494593065e95ce0b1cac791da4d1e7d78267b0c98cbd4a456","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-callback":[0,151,0,"7c281c763f07a43494593065e95ce0b1cac791da4d1e7d78267b0c98cbd4a456","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-callback-pic0":[0,151,0,"7c281c763f07a43494593065e95ce0b1cac791da4d1e7d78267b0c98cbd4a456","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-callback-pic1":[0,151,0,"7c281c763f07a43494593065e95ce0b1cac791da4d1e7d78267b0c98cbd4a456","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-callback":[0,151,0,"7c281c763f07a43494593065e95ce0b1cac791da4d1e7d78267b0c98cbd4a456","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-protocol":[0,310,0,"53308425a97b532409613345bd0f967969119b324411889c3c7321a28e61bc19","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-protocol":[0,310,0,"53308425a97b532409613345bd0f967969119b324411889c3c7321a28e61bc19","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-protocol-pic0":[0,310,0,"53308425a97b532409613345bd0f967969119b324411889c3c7321a28e61bc19","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-protocol-pic1":[0,310,0,"53308425a97b532409613345bd0f967969119b324411889c3c7321a28e61bc19","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-protocol":[0,310,0,"53308425a97b532409613345bd0f967969119b324411889c3c7321a28e61bc19","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-binding":[0,670,0,"af6011e05059a92855d029ff073c4d29cc2f172c694409763d785c6e3c3181ab","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-binding":[0,670,0,"af6011e05059a92855d029ff073c4d29cc2f172c694409763d785c6e3c3181ab","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-binding-pic0":[0,670,0,"af6011e05059a92855d029ff073c4d29cc2f172c694409763d785c6e3c3181ab","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-binding-pic1":[0,670,0,"af6011e05059a92855d029ff073c4d29cc2f172c694409763d785c6e3c3181ab","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-binding":[0,670,0,"af6011e05059a92855d029ff073c4d29cc2f172c694409763d785c6e3c3181ab","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-text_integer":[1,172,263,"55610a3aca90484e4f05b510440550de65805f539b0d7930914a4460e13e479a","27e23324ce47e3be7379084e7e636abe6a5d4ca45ed8762bd25bba7153649b3b"],"cp312-text_integer":[0,5679,0,"669f6721c457f4c6a6208dc8e31233600f3434924da97ef9370056657466eaa0","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp39-general_float":[0,7242,0,"d69383de249333a8386c5d9ae760594a57f084271d431c73053c959e59af2607","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"cp312-general_float":[0,7242,0,"d69383de249333a8386c5d9ae760594a57f084271d431c73053c959e59af2607","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-general_float-pic0":[0,7242,0,"d69383de249333a8386c5d9ae760594a57f084271d431c73053c959e59af2607","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-general_float-pic1":[0,7242,0,"d69383de249333a8386c5d9ae760594a57f084271d431c73053c959e59af2607","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-general_float":[0,7242,0,"d69383de249333a8386c5d9ae760594a57f084271d431c73053c959e59af2607","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-text_integer-pic0":[0,5679,0,"669f6721c457f4c6a6208dc8e31233600f3434924da97ef9370056657466eaa0","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"jit-text_integer-pic1":[0,5679,0,"669f6721c457f4c6a6208dc8e31233600f3434924da97ef9370056657466eaa0","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],"moved-text_integer":[0,5679,0,"669f6721c457f4c6a6208dc8e31233600f3434924da97ef9370056657466eaa0","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"]}
source_hash={"boundary":["a90d80fccc177ab026ea0b77fa90ade27cf1e1ea37b6f51fc86f73d809771d39",710],"decimal":["41650b55148d5a3f4e3104fbbd5d6bbf0a2b99bb7a01a201c84a32820572b913",283],"identity_dynamic":["221215dc396b735018682b131d7e02dbb306e9399f002048332ab9a4217a8fca",823],"fixed_numeric":["6fb847a2bad79b747ccde0c7e8b522a57ba84bb59c47b246ed9766b2e909ab28",800],"fixed_padding":["e6f5d1c8a1d6fc943e8ad1ecf57d1d7ab7e86f2e09f3a6b7554d1a7ae594924e",631],"template_binding":["2de75c0888816a7adb1dc25422ca16657e6387ea5a98f6202276da21416bc90c",4079],"template_fixed":["ae678577b12580d166fdb33b094d4a2bf7b357efe2fb51f6e616f2a9c561f268",714],"callback":["02525456bd7a700ffdbb59f663d47d95013403e48a351458e981dbb73a4be45b",1064],"protocol":["ba309b3827e1955f6c36896a3814c14584d77cd20dee1b682a2bc888c45161ba",2965],"binding":["f4351761ae3f5a0e23cea83d67237ee41e66320bac57918493e51bb0b85dbfeb",1705],"text_integer":["48026a4f866edc71cdfc569575fec4eef62f467dc601830a6062fc97ba619ccf",1741],"general_float":["07c02c7e9d9eebf17633ae76d951c2cde5f616be8a21ac68ef01f967cc00c708",2135]}
assert len(old_raw)==60 and len(source_hash)==12
frozen=dict(old_raw)
# CP39 original text_integer traceback path is verified at its actual current location below.
del frozen["cp39-text_integer"]
# Only these actual old f/F results must become exact CP; all other raw observations stay fixed.
for label in ("identity_dynamic","fixed_numeric","fixed_padding","template_fixed"):
    target=old_raw["cp312-"+label]
    assert target==old_raw["cp39-"+label] and target[0]==0
    for key in ("jit-"+label+"-pic0","jit-"+label+"-pic1","moved-"+label):
        assert old_raw[key]!=target
        frozen[key]=target
assert len(frozen)==59
h=runpy.run_path(str(ROOT/"tests/validation/linked_property_setter_gate/common.py"))
digest,run,audit,provenance,payload=(h[k] for k in ("digest","run","audit","provenance","verify_payload"))
env={k:v for k,v in os.environ.items() if not k.startswith(("PYTHON","RYUPY_"))}
env.update(NO_COLOR="1",LC_ALL="C.UTF-8",PYTHONHASHSEED="0")
cp={"39":str(Path(CP39).resolve()),"312":str(Path(CP312).resolve())}


def raw(label,p):
    for suffix,value in (("stdout",p.stdout),("stderr",p.stderr),("status",str(p.returncode).encode()+b"\n")):
        (OUT/(label+"."+suffix)).write_bytes(value)
    print("RAW",label,p.returncode,p.stdout,p.stderr[:18000],
          "stdout_B",len(p.stdout),"stderr_B",len(p.stderr),
          "stdout_sha256",hashlib.sha256(p.stdout).hexdigest(),
          "stderr_sha256",hashlib.sha256(p.stderr).hexdigest(),flush=True)
    if label in frozen:
        observed=[p.returncode,len(p.stdout),len(p.stderr),hashlib.sha256(p.stdout).hexdigest(),hashlib.sha256(p.stderr).hexdigest()]
        assert observed==frozen[label],("original identity_dynamic changed",label,observed,frozen[label])
    return p

def triple(p):return p.returncode,p.stdout,p.stderr
def semantic(p):return p.returncode,p.stdout,p.stderr if p.returncode==0 else p.stderr.splitlines()[-1:]

def metadata(pe):
    reader=ROOT/"tests/validation/source_provenance/ci/pe_metadata.py"
    assert digest(reader)=="a43bf4bb9e89ceb169b89a67c8817e8cf2312429cb251a0f36f1b9da8f469bc3"
    saved=sys.argv[:];sys.argv=[str(reader),str(pe)]
    try:
        with redirect_stdout(io.StringIO()):return runpy.run_path(str(reader))
    finally:sys.argv=saved

def runtime_abi(pe,label):
    m=metadata(pe);tables,string,sig=m["tables"],m["string"],m["signature"]
    defs={}
    wanted={("PyBuiltinFormat","Invoke"),("PyBuiltinFormat","Format"),("PyBuiltinFormat","Float"),("PyBuiltinFormat","GeneralFloat"),("PyStringTemplate","Format")}
    for i,row in enumerate(tables[2]):
        namespace,owner=string(row[2]),string(row[1])
        if namespace!="RyuPy.Runtime":continue
        end=tables[2][i+1][5] if i+1<len(tables[2]) else len(tables[6])+1
        for method in tables[6][row[5]-1:end-1]:
            name=string(method[3])
            if (owner,name) not in wanted:continue
            key=owner+"."+name
            assert method[2]&0x10 and method[0] and key not in defs
            defs[key]=sig(method[4])
    assert set(defs)=={a+"."+b for a,b in wanted},defs
    assert defs["PyBuiltinFormat.Invoke"]=="00021c1d1c1d0e",defs
    assert defs["PyBuiltinFormat.Format"]=="00031c1c1c0e",defs
    assert defs["PyBuiltinFormat.Float"]=="00021c0d0e",defs
    assert defs["PyStringTemplate.Format"]=="00041c1c1d1c1d0e1d1c",defs
    print("ACTUAL_PUBLIC_FORMAT_RUNTIME_METHODDEFS",label,digest(pe),defs,flush=True)

def native_register(pe,manifest,label,names):
    decoder=ROOT/"tests/validation/source_provenance/ci/read_pe_decoder.py"
    q=run([sys.executable,"-B",decoder,pe,"old","actual-module-ledger"],ROOT,env,timeout=180)
    if q.returncode:
        print("ACTUAL_PE_DECODER_REJECTED",label,q.returncode,q.stderr,flush=True)
        raise AssertionError(("original decoder failed; no physical proof claimed",label))
    d=json.loads(q.stdout);assert d["sha256"]==digest(pe)
    regs=[];sites=[]
    for m in d["methods"]:
        instructions=(m.get("body") or {}).get("instructions",[])
        calls=[(i["offset"],i.get("string")) for i in instructions if i.get("string")=="format"]
        routes=[]
        for i in instructions:
            t=i.get("target",{});n=t.get("name","");owner=t.get("owner","")
            if owner=="RyuPy.Runtime.PyModules" and n.startswith("Register"):
                regs.append([m["method"]["name"],i["offset"],t])
            if owner.startswith("RyuPy.Runtime.") and (n.startswith(("Call","Prepare","GetAttr","Invoke","Builtin","GetBuiltin")) or n in ("FormatValue","BindArgs")):
                routes.append([i["offset"],t])
        if calls and routes:sites.append(dict(method=m["method"]["name"],names=calls,routes=routes))
    assert regs and sites,(label,regs,sites)
    rows=json.loads(manifest.read_bytes())["modules"]
    assert "__main__" in {r["name"] for r in rows}
    (OUT/(label+"-actual-pe-routes.json")).write_text(json.dumps(dict(register=regs,sites=sites),indent=2))
    print("ACTUAL_ENTRY_PUBLIC_FORMAT_PE",label,digest(pe),"registered",regs,"sites",
          [(s["method"],s["names"],len(s["routes"])) for s in sites],flush=True)

provenance.__globals__["verify_register"]=native_register
provenance.__globals__["verify_runtime_abi"]=runtime_abi

def original_source(case):
    if "path" not in case:return case["source"].encode()
    p=ROOT/case["path"]
    blob=subprocess.check_output(["git","hash-object",p],cwd=ROOT,text=True).strip()
    assert blob==case["blob"],(p,blob)
    source=p.read_bytes()
    if "sha256" in case:assert hashlib.sha256(source).hexdigest()==case["sha256"]
    return source

def one(label,case):
    source=original_source(case)
    with tempfile.TemporaryDirectory(prefix="public-fixed-baseline-",dir=os.environ["RUNNER_TEMP"]) as temp:
        work=Path(temp);src=work/"source";src.mkdir();entry=src/"entry.py";entry.write_bytes(source)
        ambient=work/"ambient";ambient.mkdir();dest=src/"out"
        assert entry.read_bytes()==source
        assert [digest(entry),len(source)]==source_hash[label],("original source changed",label)
        print("SOURCE_SHA",label,digest(entry),len(source),"original",case.get("path"),flush=True)
        refs={t:raw("cp"+t+"-"+label,run([exe,"-IBS",entry],ambient,env,timeout=300)) for t,exe in cp.items()}
        if label=="text_integer":
            old,new=refs["39"],refs["312"]
            assert old.returncode==1 and len(old.stdout)==172 and hashlib.sha256(old.stdout).hexdigest()=="55610a3aca90484e4f05b510440550de65805f539b0d7930914a4460e13e479a"
            expected=b'Traceback (most recent call last):\n  File "'+os.fsencode(entry)+b'", line 5, in <module>\n    print(repr(value), repr(spec), repr(format(value, spec)))\nValueError: \'=\' alignment not allowed in string format specifier\n'
            assert old.stderr==expected,(old.stderr,expected)
            assert new.returncode==0 and not new.stderr
            print("ORIGINAL_CP39_VERSION_DIVERGENCE",label,str(entry),len(old.stderr),hashlib.sha256(old.stderr).hexdigest(),flush=True)
        elif case.get("expectComplete"):assert all(p.returncode==0 for p in refs.values()),("CP input did not complete",label)
        print("CP_VERSION_EQUAL",label,triple(refs["39"])==triple(refs["312"]),flush=True)
        jits=[raw("jit-"+label+"-pic"+pic,run([CLI,"--native","run",entry],ambient,dict(env,RYUPY_PIC=pic),timeout=300)) for pic in ("0","1")]
        print("JIT_EXACT",label,[[triple(p)==triple(refs[t]) for t in cp] for p in jits],flush=True)
        assert semantic(jits[0])==semantic(jits[1]),("PIC state changed observable result",label)
        build=raw("build-"+label,run([CLI,"--native","build",entry,"--onefile","-o",dest],ambient,env,timeout=1000))
        assert entry.read_bytes()==source and original_source(case)==source
        if build.returncode:
            artifacts=list(dest.rglob("entry.dll"))+list(dest.rglob("*.ilc.rsp"))+list(dest.rglob("entry.onefile/entry"))
            first=re.search(rb"\[E\d+\] Error: [^\n]+",build.stderr)
            print("STATIC_FAILURE_STAGE",label,build.returncode,first.group(0) if first else None,[str(x) for x in artifacts],flush=True)
            raise AssertionError(("formerly physical case failed to build",label,artifacts,first.group(0) if first else None))
        dist=dest/"entry.dist";bundle=dest/"entry.onefile"
        proof=provenance(dest,dist/"entry",RUNTIME_SHA,label,None)
        assert list(bundle.iterdir())==[bundle/"entry"]
        proof.update(payload(dist,bundle/"entry",src/"replay",env))
        print("ACTUAL_ILC_ONEFILE",label,json.dumps(proof,sort_keys=True),flush=True)
        moved=work/"新 位置";moved.mkdir();binary=(bundle/"entry").rename(moved/"entry")
        shutil.rmtree(src);assert not src.exists() and list(moved.iterdir())==[binary]
        assert binary.read_bytes()[:6]==b"\x7fELF\x02\x01" and digest(binary)==proof["launcher_sha256"]
        scratch=work/"extract";scratch.mkdir()
        clean=dict(PATH="",HOME=str(ambient),TMPDIR=str(scratch),PYTHONHOME="/invalid",PYTHONPATH="/invalid",DOTNET_ROOT="/invalid",LANG="C.UTF-8")
        native=raw("moved-"+label,run([binary],ambient,clean,timeout=300))
        audit(binary,work,ambient,clean,lambda p:semantic(p)==semantic(native),label)
        assert not list(scratch.iterdir()) and list(moved.iterdir())==[binary]
        result={"cp39":triple(native)==triple(refs["39"]),"cp312":triple(native)==triple(refs["312"]),
                "jit_exact":[triple(native)==triple(p) for p in jits],"jit_semantic":[semantic(native)==semantic(p) for p in jits]}
        print("NATIVE_MOVED_DIFF",label,result,flush=True)
        assert all(result["jit_exact"]),("physical raw differs from actual JIT",label,result)
        assert native.returncode==0,("candidate required physical control did not complete",label)
        if label in ("identity_dynamic","fixed_numeric","fixed_padding","template_fixed"):
            assert result["cp39"] and result["cp312"],("public fixed float did not match both CP versions",label,result)
            assert b"NotImplementedError" not in native.stdout
            if label!="identity_dynamic":
                count={"fixed_numeric":189,"fixed_padding":72,"template_fixed":4}[label]
                assert len(native.stdout.splitlines())==count+1
                print("PUBLIC_EXPLICIT_FIXED_CP_EXACT",label,count,flush=True)
        elif label=="text_integer":
            assert result["cp312"] and not result["cp39"],("old version split changed",label,result)
        elif label in ("general_float","protocol","binding","template_binding","callback"):
            assert result["cp39"] and result["cp312"],("old verified control changed",label,result)
        elif label in ("boundary","decimal"):
            assert not result["cp39"] and not result["cp312"],("out-of-scope old divergence changed",label,result)
        else:raise AssertionError(("unknown case",label))
        print("DIAGNOSTIC_CLASS",label,case.get("mode"),result,flush=True)

failed=False
for key,case in cases.items():
    if case["group"]!=GROUP:continue
    try:one(key,case)
    except Exception as exc:
        import traceback
        traceback.print_exc();print("DIAGNOSTIC_INCOMPLETE",key,repr(exc),flush=True);failed=True
assert not failed,"diagnostic incomplete"
print("PUBLIC_FIXED_SCOPED_RECEIPTS_NO_GENERAL_COMPATIBILITY_CLAIM",GROUP,flush=True)
