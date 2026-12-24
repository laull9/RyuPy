//! Linux 独立开发诊断的私有本地提交。临时与最终文件操作均相对同一已验证目录fd。
use crate::{BuildOptions, Session};
use sha2::{Digest, Sha256};
pub(crate) fn digest(bytes:&[u8])->String { format!("{:x}",Sha256::digest(bytes)) }
use anyhow::{Result, ensure};
use ryupy_codegen_cil::EmissionReport;
use ryupy_mir::LinkedProgram;
use std::path::Path;

#[cfg(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu"))]
mod platform {
    use super::*;
    use crate::diagnostic_linked_mir;
    use anyhow::{Context, bail};
    use rustix::fd::OwnedFd;
    use rustix::fs::{
        AtFlags, Mode, OFlags, RenameFlags, fstat, open, openat, renameat_with, statat, unlinkat,
    };
    use rustix::io::Errno;
    use std::ffi::OsString;
    use std::fs::{File, Metadata};
    use std::io::{BufWriter, Write};
    use std::os::unix::fs::MetadataExt;
    use std::path::{Component, PathBuf};
    use std::sync::atomic::{AtomicU64, Ordering};

    static SERIAL: AtomicU64 = AtomicU64::new(0);

    /// 父目录必须已存在；真实打开逐层拒绝符号链接。
    fn directory(path: &Path) -> Result<OwnedFd> {
        ensure!(path.is_absolute(), "linked MIR diagnostic requires an absolute path");
        let flags=OFlags::RDONLY | OFlags::DIRECTORY | OFlags::NOFOLLOW | OFlags::CLOEXEC;
        let mut fd=open("/",flags,Mode::empty())?;
        for c in path.components() {
            match c {
                Component::RootDir=>{},
                Component::Normal(name)=>fd=openat(&fd,name,flags,Mode::empty())?,
                _=>bail!("linked MIR diagnostic path has unsafe components"),
            }
        }
        Ok(fd)
    }
    fn identity(fd:&OwnedFd)->Result<(u64,u64)> {
        let s=fstat(fd)?;
        ensure!(s.st_mode & 0o077==0,"linked MIR diagnostic parent is not private (0700 or tighter required)");
        Ok((s.st_dev as u64,s.st_ino as u64))
    }
    fn absent(fd:&OwnedFd,name:&std::ffi::OsStr)->Result<()> {
        match statat(fd,name,AtFlags::SYMLINK_NOFOLLOW) {
            Err(Errno::NOENT)=>Ok(()),
            Ok(_)=>bail!("linked MIR diagnostic destination already exists"),
            Err(error)=>Err(error.into()),
        }
    }
    fn resolved_root(path:&Path)->Result<PathBuf> {
        let mut p=std::path::absolute(path)?;
        let mut suffix=Vec::new();
        loop {
            match std::fs::canonicalize(&p) {
                Ok(mut root)=>{
                    for name in suffix.into_iter().rev(){root.push(name);}
                    return Ok(root);
                }
                Err(error) if error.kind()==std::io::ErrorKind::NotFound=>{
                    // 悬空链接不是缺失目录；无法证明则拒绝。
                    match std::fs::symlink_metadata(&p) {
                        Err(e) if e.kind()==std::io::ErrorKind::NotFound=>{},
                        _=>bail!("linked MIR diagnostic cannot establish output-root identity"),
                    }
                    let Some(Component::Normal(name))=p.components().next_back() else {
                        bail!("linked MIR diagnostic cannot resolve root");
                    };
                    suffix.push(name.to_os_string());
                    ensure!(p.pop(),"linked MIR diagnostic cannot resolve root");
                }
                Err(error)=>return Err(error.into()),
            }
        }
    }
    fn same(a:&Metadata,b:&Metadata)->bool {
        a.dev()==b.dev() && a.ino()==b.ino()
    }
    fn has_ancestor(path:&Path,id:(u64,u64))->Result<bool> {
        for ancestor in path.ancestors(){
            match std::fs::metadata(ancestor) {
                Ok(m) if (m.dev(),m.ino())==id =>return Ok(true),
                Ok(_)=>{},
                Err(e) if e.kind()==std::io::ErrorKind::NotFound=>{},
                Err(e)=>return Err(e.into()),
            }
        }
        Ok(false)
    }
    fn separate(parent:&Path,parent_id:(u64,u64),roots:&[PathBuf])->Result<()> {
        for r in roots {
            let root=resolved_root(r)?;
            ensure!(!parent.starts_with(&root) && !root.starts_with(parent)
                && !has_ancestor(&root,parent_id)?, "linked MIR diagnostic must be outside source, search and artifact roots");
            match std::fs::metadata(&root) {
                Ok(m)=>ensure!(!has_ancestor(parent,(m.dev(),m.ino()))?, "linked MIR diagnostic aliases source, search or artifact root"),
                Err(e) if e.kind()==std::io::ErrorKind::NotFound=>{},
                Err(e)=>return Err(e.into()),
            }
        }
        Ok(())
    }
    struct Temporary {
        name:OsString,
        file:File,
        metadata:Metadata,
        complete_len:Option<u64>,
    }

    pub(super) struct Target {
        parent:PathBuf,
        fd:OwnedFd,
        id:(u64,u64),
        filename:OsString,
        roots:Vec<PathBuf>,
        temporary:Option<Temporary>,
        failed:bool,
    }

    impl Target {
        pub(super) fn prepare(path:&Path,opts:&BuildOptions)->Result<Self> {
            let Some(Component::Normal(filename))=path.components().next_back() else {
                bail!("linked MIR diagnostic needs a new file name");
            };
            let parent=path.parent().context("linked MIR diagnostic needs a parent")?.to_path_buf();
            let fd=directory(&parent)?;
            let id=identity(&fd)?;
            let roots:Vec<_>=std::iter::once(opts.input.parent().filter(|p|!p.as_os_str().is_empty()).unwrap_or(Path::new(".")).to_path_buf())
                .chain(std::iter::once(opts.out_dir.clone())).chain(opts.search_paths.iter().cloned()).collect();
            separate(&parent,id,&roots)?;
            absent(&fd,filename)?;
            Ok(Self { parent,fd,id,filename:filename.to_os_string(),roots,temporary:None,failed:false })
        }

        fn still_same(&self)->Result<()> {
            ensure!(identity(&directory(&self.parent)?)?==self.id && identity(&self.fd)?==self.id,
                "linked MIR diagnostic parent changed");
            separate(&self.parent,self.id,&self.roots)
        }

        fn capture_inner(&mut self,linked:&LinkedProgram,sources:&[String],report:&EmissionReport,bytes:&[u8],aot:bool)->Result<()> {
            ensure!(self.temporary.is_none(),"duplicate linked MIR diagnostic capture");
            self.still_same()?;
            absent(&self.fd,&self.filename)?;
            self.create_temp()?;
            let temporary=self.temporary.as_mut().context("linked MIR diagnostic temporary missing")?;
            let mut writer=BufWriter::new(&mut temporary.file);
            diagnostic_linked_mir::write_report(&mut writer,linked,sources,report,bytes,aot)?;
            writer.flush()?;
            drop(writer);
            temporary.file.sync_all()?;
            temporary.complete_len=Some(temporary.file.metadata()?.len());
            Ok(())
        }

        fn create_temp(&mut self)->Result<()> {
            let name:OsString=format!(".ryupy-linked-mir-{}-{}.tmp",std::process::id(),SERIAL.fetch_add(1,Ordering::Relaxed)).into();
            ensure!(name!=self.filename,"linked MIR diagnostic temporary name collision");
            let fd=openat(&self.fd,&name,OFlags::WRONLY|OFlags::CREATE|OFlags::EXCL|OFlags::NOFOLLOW|OFlags::CLOEXEC,Mode::RUSR|Mode::WUSR)?;
            let file=File::from(fd);
            let metadata=file.metadata()?;
            self.temporary=Some(Temporary{name,file,metadata,complete_len:None});
            let temporary=self.temporary.as_mut().context("linked MIR diagnostic temporary missing")?;
            ensure!(temporary.metadata.is_file() && temporary.metadata.mode()&0o077==0,"linked MIR diagnostic temporary is not private regular file");
            Ok(())
        }

        pub(super) fn capture(&mut self,linked:&LinkedProgram,sources:&[String],report:&EmissionReport,bytes:&[u8],aot:bool) {
            if self.capture_inner(linked,sources,report,bytes,aot).is_err() {
                // 保留普通构建与发布结果，绝不提交不完整报告。
                self.failed=true;
            }
        }

        fn temp_identity(&self,temp:&Temporary)->Result<bool> {
            let actual=statat(&self.fd,&temp.name,AtFlags::SYMLINK_NOFOLLOW)?;
            let opened=temp.file.metadata()?;
            Ok(same(&opened,&temp.metadata) && (actual.st_dev as u64,actual.st_ino as u64)==(opened.dev(),opened.ino())
                && actual.st_mode&0o170000==0o100000)
        }
        fn finish_inner(&mut self)->Result<()> {
            ensure!(!self.failed,"linked MIR diagnostic capture incomplete");
            self.still_same()?;
            absent(&self.fd,&self.filename)?;
            let temp=self.temporary.as_ref().context("linked MIR diagnostic not captured")?;
            ensure!(self.temp_identity(temp)? && temp.complete_len==Some(temp.file.metadata()?.len()),"linked MIR diagnostic temporary changed");
            renameat_with(&self.fd,&temp.name,&self.fd,&self.filename,RenameFlags::NOREPLACE)?;
            let published=statat(&self.fd,&self.filename,AtFlags::SYMLINK_NOFOLLOW)?;
            let opened=temp.file.metadata()?;
            ensure!((published.st_dev as u64,published.st_ino as u64)==(opened.dev(),opened.ino()) && published.st_mode&0o170000==0o100000 && opened.len()==temp.complete_len.unwrap_or(0) && identity(&directory(&self.parent)?)?==self.id,
                "linked MIR diagnostic publication identity changed");
            self.temporary=None;
            Ok(())
        }

        pub(super) fn finish(mut self) {
            if self.finish_inner().is_err() {
                eprintln!("linked MIR diagnostic unavailable (ordinary build succeeded; no complete report confirmed)");
            } else {
                eprintln!("linked MIR diagnostic complete (local redacted report)");
            }
        }
    }

    impl Drop for Target {
        fn drop(&mut self) {
            if let Some(temp)=&self.temporary {
                if self.temp_identity(temp).is_ok_and(|ok|ok) {
                    let _=unlinkat(&self.fd,&temp.name,AtFlags::empty());
                }
            }
        }
    }

    #[cfg(test)]
    mod tests {
        use super::*;
        use std::os::unix::fs::{PermissionsExt, symlink};

        fn fixture(root:&Path)->(BuildOptions,PathBuf) {
            let src=root.join("src");
            let output=root.join("output");
            let reports=root.join("reports");
            for p in [&src,&output,&reports] { std::fs::create_dir(p).unwrap(); }
            std::fs::set_permissions(&reports,std::fs::Permissions::from_mode(0o700)).unwrap();
            let input=src.join("entry.py");
            std::fs::write(&input,"print(1)\n").unwrap();
            (BuildOptions{input,out_dir:output,aot:false,search_paths:vec![]},reports)
        }
        #[test]
        fn diagnostic_rejects_existing_and_linked_destination() {
            let root=crate::test_temp::Root::new("linked-mir-paths");
            let (opts,reports)=fixture(&root);
            let file=reports.join("graph.jsonl");
            std::fs::write(&file,"unchanged").unwrap();
            assert!(Target::prepare(&file,&opts).is_err());
            let alias=reports.join("linked.jsonl");
            symlink(&file,&alias).unwrap();
            assert!(Target::prepare(&alias,&opts).is_err());
            assert_eq!(std::fs::read(&file).unwrap(),b"unchanged");
            let parent_link=root.join("parent-link");
            symlink(&reports,&parent_link).unwrap();
            assert!(Target::prepare(&parent_link.join("new.jsonl"),&opts).is_err());
            assert!(Target::prepare(&opts.out_dir.join("bad.jsonl"),&opts).is_err());
        }
        #[test]
        fn diagnostic_no_overwrite_after_capture() {
            let root=crate::test_temp::Root::new("linked-mir-race");
            let (opts,reports)=fixture(&root);
            let file=reports.join("graph.jsonl");
            let mut target=Target::prepare(&file,&opts).unwrap();
            target.create_temp().unwrap();
            let temp=target.temporary.as_mut().unwrap();
            temp.file.write_all(b"complete").unwrap();
            temp.file.sync_all().unwrap();
            temp.complete_len=Some(8);
            let temp_path=reports.join(&temp.name);
            std::fs::write(&file,"competitor").unwrap();
            assert!(target.finish_inner().is_err());
            drop(target);
            assert_eq!(std::fs::read(&file).unwrap(),b"competitor");
            assert!(!temp_path.exists());
        }
        #[test]
        fn diagnostic_atomic_success_and_private_mode() {
            let root=crate::test_temp::Root::new("linked-mir-success");
            let (opts,reports)=fixture(&root);
            let file=reports.join("graph.jsonl");
            let mut target=Target::prepare(&file,&opts).unwrap();
            target.create_temp().unwrap();
            let temp=target.temporary.as_mut().unwrap();
            temp.file.write_all(b"complete").unwrap();
            temp.file.sync_all().unwrap();
            temp.complete_len=Some(8);
            assert!(!file.exists());
            target.finish_inner().unwrap();
            assert_eq!(std::fs::read(&file).unwrap(),b"complete");
            assert_eq!(std::fs::metadata(&file).unwrap().mode()&0o077,0);
            assert_eq!(std::fs::read_dir(&reports).unwrap().count(),1);
        }
    }
}
#[cfg(not(all(target_os = "linux", target_arch = "x86_64", target_env = "gnu")))]
mod platform {
    use super::*;
    pub(super) struct Target;
    impl Target {
        pub(super) fn prepare(_path:&Path,_opts:&BuildOptions)->Result<Self>{
            anyhow::bail!("linked MIR diagnostic currently requires Linux glibc x64")
        }
        pub(super) fn capture(&mut self,_linked:&LinkedProgram,_sources:&[String],_report:&EmissionReport,_bytes:&[u8],_aot:bool) {}
        pub(super) fn finish(self) {}
    }
}
pub(crate) struct Target(platform::Target);
impl Target {
    pub(crate) fn prepare(sess:&Session,opts:&BuildOptions,resources:Option<&Path>)->Result<Option<Self>> {
        let Some(path)=sess.diagnostic_linked_mir.as_deref() else{return Ok(None)};
        ensure!(resources.is_none() && !sess.wheel_resources && !sess.legacy_onefile_layout
            && !sess.detached_onefile && !sess.fixed_binding_build && sess.cpython_provider.is_none()
            && sess.cpython_native_components.is_none() && sess.cpython_modules.is_empty()
            && sess.cpython_dynamic_modules.is_empty() && !sess.cpython_entry
            && sess.bundle_data.is_none() && sess.native_locales.is_none() && sess.distribution_metadata.is_none()
            && sess.instance_modules.is_empty() && !sess.instance_direct_globals && !sess.instance_owned_closures
            && !sess.discover_owned_closures && !sess.experimental_package_globals && !sess.native_aot_package
            && sess.experimental_instance_star_source.is_none() && !sess.experimental_instance_star_overlap
            && sess.experimental_instance_star_plan.is_none() && !sess.experimental_stock_thin_functions
            && !sess.experimental_stock_module_namespaces && !sess.require_cil_import_plan && !sess.omit_compiled_sources
            && !sess.trace_product_v1 && !sess.experimental_direct_accumulator && !sess.experimental_foreach_accumulator
            && !sess.experimental_records_increment && !sess.experimental_leaf_inline && !sess.diagnostic_scalar_slp
            && !sess.experimental_packed_slp && sess.module_environment_policy==crate::ModuleEnvironmentPolicy::CatalogOnly,
            "linked MIR diagnostic only supports ordinary native build JIT/standalone");
        #[cfg(feature="native-forward")]
        ensure!(sess.frozen_forward_bank.is_none(),"linked MIR diagnostic excludes experimental forwarding");
        #[cfg(feature="native-text-abi")]
        ensure!(!sess.experimental_native_text_abi,"linked MIR diagnostic excludes experimental text ABI");
        Ok(Some(Self(platform::Target::prepare(path,opts)?)))
    }
    pub(crate) fn capture(&mut self,linked:&LinkedProgram,sources:&[String],report:&EmissionReport,bytes:&[u8],aot:bool) {
        self.0.capture(linked,sources,report,bytes,aot);
    }
    pub(crate) fn finish(self){self.0.finish();}
}
