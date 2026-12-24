# Standalone verifier type/shape preflight. No actual application compile or execution.
import ast,hashlib,json,pathlib,re,sys,tempfile
from statistics import median
from collections import Counter,defaultdict
from types import SimpleNamespace
P=pathlib.Path
src=P(__file__).with_name("check.py")
source=src.read_bytes()
tree=ast.parse(source,str(src))
compile(source,str(src),'exec')
hashes=[ast.unparse(n.args[0]) for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='H']
expected=Counter(["r.stdout","r.stderr","raw","manifest","manifest","p.read_bytes()","(candidate / 'runtime/RyuPy.Runtime/PyPackedLiteralTuple.cs').read_bytes()","(receipts / 'stock-RyuPy.Runtime.dll').read_bytes()","path.read_bytes()","runtime.read_bytes()","target.read_bytes()","exe.read_bytes()","p.read_bytes()","runtime.read_bytes()","oracle[1]","oracle[1]","oracle[1]"])
assert Counter(hashes)==expected,(hashes,expected)
print("CHECKER_HASH_ARGUMENTS",len(hashes),hashes)
wanted={'receipt','eq','dump','parse_plan','unpack_tokens','int_operand','init_map','physical_fields','size_alloc_gate','identities'}
funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in wanted]
assert {n.name for n in funcs}==wanted
H=lambda b:hashlib.sha256(b).hexdigest()
exec(compile(ast.Module(body=funcs,type_ignores=[]),str(src),'exec'),globals())
cp=SimpleNamespace(returncode=0,stdout=b"test\n",stderr=b"")
assert receipt(cp)['stdout_sha']==H(b"test\n") and eq(cp,cp)
assert identities(b"abc\nID_test True\nx\n")== (b"abc\nx\n",{'ID_test':'ID_test True'})
stock_pe,candidate_pe,attrs=map(P,sys.argv[1:])
stock=json.loads(stock_pe.read_bytes());candidate=json.loads(candidate_pe.read_bytes());a=json.loads(attrs.read_bytes())
assert stock['assembly_sha256']==a['stock']['sha']=='d2f9ad9938c6860e2b6fbf7b5f1cd068bf52e850d2b243bb682d92ffa003f6c7'
assert candidate['assembly_sha256']==a['candidate']['sha']=='99e9d6e153bb6fab03e27c586ae7f4fca97294290e496c6aecb559239517e960'
assert stock['runtime_method_signatures']==[] and candidate['runtime_method_signatures']==['00021C1D1C0E']
assert a['stock']['attrs']['AssemblyProductAttribute']==a['candidate']['attrs']['AssemblyProductAttribute']=='72aa23da344f6bd08b9663d7e0ab9a41af8a050b'
assert a['stock']['attrs']['AssemblyInformationalVersionAttribute']=='1.0.0+72aa23da344f6bd08b9663d7e0ab9a41af8a050b'
assert a['candidate']['attrs']['AssemblyInformationalVersionAttribute']=='1.0.0+f831537276c913d2a46e1fdbf5227cc99768c3dd'
print("ACTUAL_STOCK_CANDIDATE_RUNTIME_READER_PRECHECK",stock['assembly_sha256'],candidate['assembly_sha256'],candidate['runtime_method_signatures'],a,flush=True)
def ins(op,operand='',target=''):return dict(op=op,operand=operand,target=target)
def i8(i):return ins('ldc.i8',i.to_bytes(8,'little',signed=True).hex())
box=ins('call',target='RyuPy.Runtime.PyOps::BoxInt')
field1='__lit_a';field2='__lit_b';pn='__packed_literal_pool_v1'
f={'private_static':True,'owner':'RyuPy.Generated.Module','signature':'061C'}
pf={'private_static':True,'owner':'RyuPy.Generated.Module','signature':'061D1C'}
units=[0x504c,1,2,1,1,0,2,1,2]
summary={'roots':1,'pool':2,'packed_only':1,'shared':1}
old={'fields':{field1:f,field2:f},'references':{field1:{'__init_literals|stsfld':1,'f|ldsfld':1},field2:{'__init_literals|stsfld':1,'f|ldsfld':1,'outside|ldsfld':1}},'initializer':[i8(1000),box,ins('stsfld',target='Field:'+field1),i8(1001),box,ins('stsfld',target='Field:'+field2)],'packed_calls':[],'packed_member_signatures':[],'box_i64_sites':0,'box_int_helper_sites':2,'new_object_array_sites':1,'instructions':10}
new={'fields':{field2:f,pn:pf},'references':{field2:{'__init_literals|stsfld':1,'outside|ldsfld':1},pn:{'__init_literals|stsfld':1,'__init_literals|ldsfld':2,'f|ldsfld':1}},'initializer':[ins('ldc.i4.2'),ins('newarr',target='System.Object'),ins('stsfld',target='Field:'+pn),ins('ldsfld',target='Field:'+pn),ins('ldc.i4.0'),i8(1000),box,ins('stelem.ref'),ins('ldsfld',target='Field:'+pn),ins('ldc.i4.1'),i8(1001),box,ins('dup'),ins('stsfld',target='Field:'+field2),ins('stelem.ref')],'packed_calls':[{'method':'f','units':units}],'packed_member_signatures':['00021C1D1C0E'],'box_i64_sites':0,'box_int_helper_sites':2,'new_object_array_sites':1,'instructions':10}
with tempfile.TemporaryDirectory() as td:
    d=P(td)
    p=d/'actual-packed-plan.txt'
    p.write_text('schema=1 status=applied roots=1 pool=2 packed_only=1 shared=1\nKEY 0 1000 packed-only\nKEY 1 1001 shared\nROOT module=0 function=1 block=0 site=2 codegen=f leaves=2 tuples=1 depth=1 data='+json.dumps(units)+'\n')
    s,keys,roots=parse_plan(p);assert s==summary and unpack_tokens(roots[0],keys)=={1000:1,1001:1}
    m={'stock':{'info':old},'default':{'info':old},'packed':{'info':new,'audit':d}}
    assert physical_fields(m,'synthetic-verifier-only',summary)['actual_exact_blob_matches']==1
    new['references'][pn]['bad|ldsfld']=1
    try:physical_fields(m,'synthetic-verifier-only',summary)
    except AssertionError:pass
    else:raise AssertionError('unexpected pool ref accepted')
    del new['references'][pn]['bad|ldsfld']
    def arm(m,e,d,a):return dict(managed_B=m,exe_B=e,dist_B=d,alloc=a,inventory={'entry':{'bytes':e,'sha':'x'},'internal/NOTICE':{'bytes':1,'sha':'y'}})
    m={'stock':arm(1000000,10000000,20000000,[100000,100000,100000]),'default':arm(1000000,10000000,20000000,[100000,100000,100000]),'packed':arm(700000,9700000,19700000,[100000,100000,100000])}
    assert all(size_alloc_gate(m,'synthetic-verifier-only')['thresholds'].values())
    m['packed']['managed_B']=900000
    assert not size_alloc_gate(m,'synthetic-verifier-only')['thresholds']['managed_B']
print("SYNTHETIC_CHECKER_PARSE_AND_FIELD_SHAPE_GATE_PASS_NO_APPLICATION_CLAIM",flush=True)
