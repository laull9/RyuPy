//! 独立 Windows 文件共享与句柄属性实验；仅操作 runner 自建的有限数据树，不编译或修改产品。
#![forbid(unsafe_code)]
use std::{env,fs::{self,File,OpenOptions},io::{self,Read,Write},path::{Path,PathBuf},sync::mpsc,thread};
use std::os::windows::fs::{MetadataExt,OpenOptionsExt,symlink_file};
const REPARSE:u32=0x400; const OPEN_REPARSE:u32=0x00200000; const BACKUP:u32=0x02000000;
fn open(path:&Path,dir:bool)->io::Result<File>{
    OpenOptions::new().read(true).share_mode(1).custom_flags(OPEN_REPARSE|if dir{BACKUP}else{0}).open(path)
}
fn check(f:&File,dir:bool)->io::Result<()> {
    let m=f.metadata()?;
    if m.file_attributes() & REPARSE!=0 || (if dir{!m.is_dir()}else{!m.is_file()}) {
        return Err(io::Error::new(io::ErrorKind::InvalidData,"not a plain requested kind"));
    }
    Ok(())
}
fn denied(name:&str,r:io::Result<()>){let e=r.expect_err(name);println!("SHARE_REFUSAL {name} {:?} {:?}",e.kind(),e.raw_os_error());assert!(matches!(e.raw_os_error(),Some(5|32|33)), "{name}: {e}");}
fn main()->io::Result<()>{
    let own=PathBuf::from(env::args_os().nth(1).unwrap()); assert!(own.is_absolute()&&!own.exists());fs::create_dir(&own)?;
    let child=own.join("inputs");fs::create_dir(&child)?;let leaf=child.join("ordinary.txt");let other=child.join("sibling.txt");
    fs::write(&leaf,b"alpha")?;fs::write(&other,b"bravo")?;
    let baseline=fs::metadata(&leaf)?.modified()?;OpenOptions::new().write(true).open(&other)?.set_modified(baseline)?;
    assert_eq!(fs::metadata(&leaf)?.len(),fs::metadata(&other)?.len());
    assert_eq!(fs::metadata(&other)?.modified()?,baseline);
    let junction=own.join("inside-junction");
    let r=std::process::Command::new(env::var_os("COMSPEC").unwrap()).args(["/d","/c","mklink","/J"]).arg(&junction).arg(&child).output()?;
    assert!(r.status.success(),"{:?}",r.stderr);
    let j=open(&junction,true)?;assert_ne!(j.metadata()?.file_attributes() & REPARSE,0);assert!(check(&j,true).is_err());drop(j);
    let symlink=own.join("inside-file-link");
    match symlink_file(&leaf,&symlink){
        Ok(())=>{let f=open(&symlink,false)?;assert_ne!(f.metadata()?.file_attributes() & REPARSE,0);assert!(check(&f,false).is_err());println!("NOFOLLOW_FILE_LINK observed-and-rejected");}
        Err(e)=>println!("NOFOLLOW_FILE_LINK UNVERIFIED os={:?}",e.raw_os_error())
    }
    let mut parents=Vec::new();
    for path in child.ancestors().collect::<Vec<_>>().into_iter().rev(){
        let f=open(path,true)?;check(&f,true)?;parents.push(f);
    }
    assert!(check(&parents[parents.len()-1],false).is_err());
    let mut file=open(&leaf,false)?;check(&file,false)?;assert!(check(&file,true).is_err());
    // 两个受控线程只同步正常共享冲突；不替换检查与打开之间的路径，不读取临时树外内容。
    let (send,recv)=mpsc::channel();let dir=child.clone();let name=leaf.clone();let dest=own.join("moved");
    let t=thread::spawn(move||{let duplicate=fs::read(&name).unwrap();assert_eq!(duplicate,b"alpha");
        denied("write open",OpenOptions::new().write(true).open(&name).map(drop));
        denied("rename open file",fs::rename(&name,dir.join("renamed.txt")));
        denied("rename open dir",fs::rename(&dir,&dest));send.send(()).unwrap();
    });recv.recv().unwrap();t.join().unwrap();
    let mut bytes=Vec::new();file.read_to_end(&mut bytes)?;assert_eq!(bytes,b"alpha");check(&file,false)?;drop(file);drop(parents);
    // 同一相对名称和字节数的正常替换只有在关闭句柄后进行；不以 size/mtime 宣称身份。
    let keep=child.join("old.txt");fs::rename(&leaf,&keep)?;fs::rename(&other,&leaf)?;assert_eq!(fs::read(&leaf)?,b"bravo");
    let mut w=OpenOptions::new().append(true).open(&leaf)?;w.write_all(b"!")?;drop(w);
    fs::rename(&child,own.join("moved"))?;assert_eq!(fs::read(own.join("moved/ordinary.txt"))?,b"bravo!");
    println!("WIN_LIVE_HANDLE_RECEIPT junction=reparse type-mismatch=rejected parent+file=held read=ok after-release-write-rename=ok");
    Ok(())
}
