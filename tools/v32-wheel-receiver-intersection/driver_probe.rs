//! 仅实际本次交集负控：测试公开driver与其真实源码图，不生成伪造结果或提交修改。
use super::*;
use std::path::PathBuf;

#[test]
fn actual_wheel_and_receiver_permissions_remain_disjoint() {
    let spec=std::env::var_os("V32_INTERSECTION_SPEC").unwrap();
    let input:serde_json::Value=serde_json::from_slice(&std::fs::read(spec).unwrap()).unwrap();
    let path=|name:&str|PathBuf::from(input[name].as_str().unwrap());
    let entry=path("entry"); let site=path("site"); let request=path("request"); let out=path("out");
    assert!(entry.is_file() && site.is_dir() && request.is_file() && !out.exists());
    let defaults=||Session{wheel_resources:true,experimental_native_star_receiver:true,..Default::default()};
    let options=BuildOptions{input:entry.clone(),out_dir:out.clone(),aot:true,search_paths:vec![site.clone()]};
    let mut caller=defaults();
    let error=build_with_resources(&mut caller,&options,Some(&request)).err().expect("driver must reject before output");
    assert!(format!("{error:#}").contains("wheel 资源只接受普通原生显式目录发布"),"{error:#}");
    assert!(!out.exists());
    println!("V32_REAL_DRIVER_WHEEL_RECEIVER_PREEMIT {error:#}");

    let mut discovery=defaults();
    let (sources,_)=modules::load_build_graph(&mut discovery,&entry,&[site.clone()],false).unwrap();
    assert!(sources.iter().any(|source|source.name=="origin"
        && source.hard && module_environments::direct_globals_candidate(&discovery,source)));
    assert!(sources.iter().any(|source|source.name=="tzdata" && source.hard));
    let mut linked=defaults();
    // 直接从真实闭图进入驱动内部编译路径，单独证明不依赖CLI或发布前言的保护。
    let error=compile_linked(&mut linked,&entry,&[site],true,Some(&request)).err().expect("linked graph must reject");
    assert!(format!("{error:#}").contains("wheel 资源首切不授权自动/显式实例、候选源码或缺请求"),"{error:#}");
    assert!(!out.exists());
    println!("V32_REAL_LINKED_ORDINARY_OWNER_AND_WHEEL_PREEMIT {error:#}");
}
