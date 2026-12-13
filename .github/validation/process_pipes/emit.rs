// 仅临时检验副本上的私有单测，复用真实 driver linked compile，不修改生产输出逻辑。
#[test]
fn private_pipe_shape_50191f() {
    let out = PathBuf::from(std::env::var_os("PIPE_GATE_DIR").unwrap());
    let optional = std::env::var_os("PIPE_MD_ONLY").is_some();
    let tree = out.join("original");
    let source = if optional { tree.join("markdown/__main__.py") } else { out.join("guest.py") };
    let search = if optional { vec![tree] } else { vec![] };
    for (name, aot) in [("jit",false),("aot",true),("markdown",false)] {
        if optional != (name=="markdown") {continue;}
        let mut s = Session::default();
        // 低层 compile_linked 不替调用方打开 JIT 的编译器源码目录。
        // 对可选原包按 build_with_resources_inner 相同策略交付私有输出根；
        // 不声明实例、不注入模块、不替换 find_spec 或伪造元数据。
        if optional {
            assert!(!aot && optional_sources::enabled(&s, aot));
            s.default_source_state.output = Some(out.join("jit-catalog"));
        }
        let (mut p,_,_) = compile_linked(&mut s,&source,&search,aot,None).unwrap();
        if optional {
            // 这是对已有认证结果的断言，不以名字签发权限。
            for module in ["html", "html.parser", "html.entities", "_markupbase"] {
                let row = s.module_environment_report.iter().find(|r| r.module == module).unwrap();
                assert!(row.catalog_authenticated && row.candidate && row.compiled, "{row:?}");
                eprintln!("catalog-receipt {row:?}");
            }
        }
        assert!(p.external_provider.is_none() && p.trace_product.is_none());
        let opts = ryupy_codegen_cil::EmitOptions {
            assembly_name: "Guest".into(),
            entry_source_path: Some(source.to_string_lossy().into_owned()),
        };
        let target = out.join(name);
        std::fs::create_dir_all(&target).unwrap();
        let emit = |m: &ryupy_mir::LinkedProgram,rid: &str|
            ryupy_codegen_cil::emit_process_pipes_cp31213_v1(m,&opts,rid);
        for bad in ["", "linux-arm64", "win-x64", "linux-musl-x64", "osx-x64"] {
            assert!(emit(&p,bad).is_err());
        }
        let trial = emit(&p,"linux-x64").unwrap();
        let legacy = ryupy_codegen_cil::emit_source_assembly_with_report(&p,&opts).unwrap();
        assert_ne!(trial.bytes,legacy.bytes);
        assert!(trial.bytes.starts_with(b"MZ"));
        std::fs::write(target.join("Guest.dll"),&trial.bytes).unwrap();
        std::fs::write(target.join("init.txt"), if p.native_modules.inspect {"full"} else {"base"}).unwrap();
        std::fs::write(target.join("Control.dll"),&legacy.bytes).unwrap();
        eprintln!("arm={name} inspect={} provider=false trace=false", p.native_modules.inspect);
        // 真实 trace 证书来自项目现有 fixture；provider 负例只改归属字段，不作为真实桥闭包。
        p.external_provider = Some("ryupy-cpython.json".into());
        assert!(emit(&p,"linux-x64").is_err());
    }
    if optional {return;}
    let mut s=Session {trace_product_v1:true,..Default::default()};
    let f=Path::new(env!("CARGO_MANIFEST_DIR")).join("../../tests/validation/generator_product/goldens/a_all_miss.py");
    let (p,_,_)=compile_linked(&mut s,&f,&[],false,None).unwrap();
    assert!(p.trace_product.is_some());
    let opts=ryupy_codegen_cil::EmitOptions{assembly_name:"TraceDenied".into(),entry_source_path:None};
    assert!(ryupy_codegen_cil::emit_process_pipes_cp31213_v1(&p,&opts,"linux-x64").is_err());
}
