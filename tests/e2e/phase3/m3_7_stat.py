# 以本机 CPython 的 _stat 为准；不要用 Python 回退实现的位包含关系推断文件类型。
import stat
from stat import S_IFMT, S_IMODE, S_ISDIR, S_ISREG

for name in (
    "ST_MODE", "ST_INO", "ST_DEV", "ST_NLINK", "ST_UID", "ST_GID", "ST_SIZE",
    "ST_ATIME", "ST_MTIME", "ST_CTIME", "S_IFDIR", "S_IFCHR", "S_IFBLK", "S_IFREG",
    "S_IFIFO", "S_IFLNK", "S_IFSOCK", "S_IFDOOR", "S_IFPORT", "S_IFWHT",
    "S_ISUID", "S_ISGID", "S_ENFMT", "S_ISVTX", "S_IREAD", "S_IWRITE", "S_IEXEC",
    "S_IRWXU", "S_IRUSR", "S_IWUSR", "S_IXUSR", "S_IRWXG", "S_IRGRP", "S_IWGRP",
    "S_IXGRP", "S_IRWXO", "S_IROTH", "S_IWOTH", "S_IXOTH", "UF_NODUMP",
    "UF_IMMUTABLE", "UF_APPEND", "UF_OPAQUE", "UF_NOUNLINK", "UF_COMPRESSED",
    "UF_HIDDEN", "SF_ARCHIVED", "SF_IMMUTABLE", "SF_APPEND", "SF_NOUNLINK",
    "SF_SNAPSHOT", "FILE_ATTRIBUTE_READONLY", "FILE_ATTRIBUTE_HIDDEN",
    "FILE_ATTRIBUTE_SYSTEM", "FILE_ATTRIBUTE_DIRECTORY", "FILE_ATTRIBUTE_ARCHIVE",
    "FILE_ATTRIBUTE_DEVICE", "FILE_ATTRIBUTE_NORMAL", "FILE_ATTRIBUTE_TEMPORARY",
    "FILE_ATTRIBUTE_SPARSE_FILE", "FILE_ATTRIBUTE_REPARSE_POINT", "FILE_ATTRIBUTE_COMPRESSED",
    "FILE_ATTRIBUTE_OFFLINE", "FILE_ATTRIBUTE_NOT_CONTENT_INDEXED", "FILE_ATTRIBUTE_ENCRYPTED",
    "FILE_ATTRIBUTE_INTEGRITY_STREAM", "FILE_ATTRIBUTE_VIRTUAL", "FILE_ATTRIBUTE_NO_SCRUB_DATA",
    "IO_REPARSE_TAG_SYMLINK", "IO_REPARSE_TAG_MOUNT_POINT", "IO_REPARSE_TAG_APPEXECLINK",
):
    value = getattr(stat, name, None)
    print(name, value, type(value) is int)

# 覆盖全部类型掩码，含若干看似有目录位或常规文件位的非目录、非常规文件。
for kind in range(16):
    mode = (kind << 12) | 0o7641
    print(S_IFMT(mode), S_IMODE(mode), S_ISDIR(mode), S_ISREG(mode), stat.S_ISSOCK(mode),
          stat.S_ISFIFO(mode), stat.S_ISLNK(mode), stat.S_ISCHR(mode), stat.S_ISBLK(mode),
          stat.S_ISWHT(mode), stat.S_ISDOOR(mode), stat.S_ISPORT(mode), stat.filemode(mode))

class IndexOnly:
    def __index__(self):
        raise ValueError("must not run")

for mode in (True, False, 0, 0o7777, 0xFFFF, 65536, 0xFFFFFFFF, 1 << 32,
             1 << 64, -1, -1 << 99, None, "123", 4.0, IndexOnly()):
    try:
        print(S_IFMT(mode), S_IMODE(mode), stat.filemode(mode))
    except TypeError as error:
        print("type", str(error))
    except OverflowError as error:
        print("range", str(error))

try:
    S_ISDIR(mode=0)
except TypeError as error:
    print(str(error))
try:
    S_ISREG()
except TypeError as error:
    print(str(error))

saved = stat.S_IFREG
stat.S_IFREG = 0
print(stat.S_IFREG, S_ISREG(saved), S_ISREG(0), stat.filemode(saved))
stat.S_IFREG = saved
