// 原生 errno：按发布 ABI 选择完整符号列；未审计目标不注册，绝不套用宿主或 Linux 的值。
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace RyuPy.Runtime;

internal static class PyErrno
{
    internal static void Register()
    {
        string rid = RuntimeInformation.RuntimeIdentifier;
        if (rid is not ("linux-x64" or "osx-arm64" or "win-x64")) return;
        var attrs = new Lazy<Dictionary<string, object?>>(() =>
            Create(rid, (long)PySystemVersion.VersionInfo.GetAttr("minor")!));
        PyModules.RegisterNativeLazy("errno", "", "", () => { },
            key => attrs.Value.TryGetValue(key, out object? value) ? value
                : throw new PyAttributeError($"module 'errno' has no attribute '{key}'"),
            (_, key, value) => attrs.Value[key] = value);
    }

    internal static Dictionary<string, object?> Create(string rid, long minor)
    {
        object reverse = PyOps.MakeDict();
        var attributes = new Dictionary<string, object?> { ["errorcode"] = reverse };
        void Add(string name, long linux, long darwin, long windows, int since = 9)
        {
            long code = rid switch
            {
                "linux-x64" => linux,
                "osx-arm64" => darwin,
                "win-x64" => windows,
                _ => throw new PlatformNotSupportedException(rid),
            };
            if (code == 0 || minor < since) return;
            attributes.Add(name, code);
            // 同编号按真实登记顺序更新名称，不改变逆表键的首次位置。
            PyOps.SetItem(reverse, code, name);
        }

        // 列：glibc x64、Darwin arm64（至 EQFULL）、UCRT x64 + Winsock，0 表示该 ABI 不公开。
        Add("ENODEV", 19, 19, 19);
        Add("ENOCSI", 50, 0, 0);
        Add("EHOSTUNREACH", 113, 65, 10065);
        Add("ENOMSG", 42, 91, 122);
        Add("EUCLEAN", 117, 0, 0);
        Add("EL2NSYNC", 45, 0, 0);
        Add("EL2HLT", 51, 0, 0);
        Add("ENODATA", 61, 96, 120);
        Add("ENOTBLK", 15, 15, 0);
        Add("ENOSYS", 38, 78, 40);
        Add("EPIPE", 32, 32, 32);
        Add("EINVAL", 22, 22, 22);
        Add("EOVERFLOW", 75, 84, 132);
        Add("EADV", 68, 0, 0);
        Add("EINTR", 4, 4, 4);
        Add("EUSERS", 87, 68, 10068);
        Add("ENOTEMPTY", 39, 66, 41);
        Add("ENOBUFS", 105, 55, 10055);
        Add("EPROTO", 71, 100, 134);
        Add("EREMOTE", 66, 71, 10071);
        Add("ENAVAIL", 119, 0, 0);
        Add("ECHILD", 10, 10, 10);
        Add("ELOOP", 40, 62, 10062);
        Add("EXDEV", 18, 18, 18);
        Add("E2BIG", 7, 7, 7);
        Add("ESRCH", 3, 3, 3);
        Add("EMSGSIZE", 90, 40, 10040);
        Add("EAFNOSUPPORT", 97, 47, 10047);
        Add("EBADR", 53, 0, 0);
        Add("EHOSTDOWN", 112, 64, 10064);
        Add("EPFNOSUPPORT", 96, 46, 10046);
        Add("ENOPROTOOPT", 92, 42, 10042);
        Add("EBUSY", 16, 16, 16);
        Add("EWOULDBLOCK", 11, 35, 10035);
        Add("EBADFD", 77, 0, 0);
        Add("EDOTDOT", 73, 0, 0);
        Add("EISCONN", 106, 56, 10056);
        Add("ENOANO", 55, 0, 0);
        Add("ESHUTDOWN", 108, 58, 10058);
        Add("ECHRNG", 44, 0, 0);
        Add("ELIBBAD", 80, 0, 0);
        Add("ENONET", 64, 0, 0);
        Add("EBADE", 52, 0, 0);
        Add("EBADF", 9, 9, 9);
        Add("EMULTIHOP", 72, 95, 0);
        Add("EIO", 5, 5, 5);
        Add("EUNATCH", 49, 0, 0);
        Add("EPROTOTYPE", 91, 41, 10041);
        Add("ENOSPC", 28, 28, 28);
        Add("ENOEXEC", 8, 8, 8);
        Add("EALREADY", 114, 37, 10037);
        Add("ENETDOWN", 100, 50, 10050);
        Add("ENOTNAM", 118, 0, 0);
        Add("EACCES", 13, 13, 13);
        Add("ELNRNG", 48, 0, 0);
        Add("EILSEQ", 84, 92, 42);
        Add("ENOTDIR", 20, 20, 20);
        Add("ENOTUNIQ", 76, 0, 0);
        Add("EPERM", 1, 1, 1);
        Add("EDOM", 33, 33, 33);
        Add("EXFULL", 54, 0, 0);
        Add("ECONNREFUSED", 111, 61, 10061);
        Add("EISDIR", 21, 21, 21);
        Add("EPROTONOSUPPORT", 93, 43, 10043);
        Add("EROFS", 30, 30, 30);
        Add("EADDRNOTAVAIL", 99, 49, 10049);
        Add("EIDRM", 43, 90, 111);
        Add("ECOMM", 70, 0, 0);
        Add("ESRMNT", 69, 0, 0);
        Add("EREMOTEIO", 121, 0, 0);
        Add("EL3RST", 47, 0, 0);
        Add("EBADMSG", 74, 94, 104);
        Add("ENFILE", 23, 23, 23);
        Add("ELIBMAX", 82, 0, 0);
        Add("ESPIPE", 29, 29, 29);
        Add("ENOLINK", 67, 97, 121);
        Add("ENETRESET", 102, 52, 10052);
        Add("ETIMEDOUT", 110, 60, 10060);
        Add("ENOENT", 2, 2, 2);
        Add("EEXIST", 17, 17, 17);
        Add("EDQUOT", 122, 69, 10069);
        Add("ENOSTR", 60, 99, 125);
        Add("EBADSLT", 57, 0, 0);
        Add("EBADRQC", 56, 0, 0);
        Add("ELIBACC", 79, 0, 0);
        Add("EFAULT", 14, 14, 14);
        Add("EFBIG", 27, 27, 27);
        Add("EDEADLK", 35, 11, 36);
        Add("ENOTCONN", 107, 57, 10057);
        Add("EDESTADDRREQ", 89, 39, 10039);
        Add("ELIBSCN", 81, 0, 0);
        Add("ENOLCK", 37, 77, 39);
        Add("EISNAM", 120, 0, 0);
        Add("ECONNABORTED", 103, 53, 10053);
        Add("ENETUNREACH", 101, 51, 10051);
        Add("ESTALE", 116, 70, 10070);
        Add("ENOSR", 63, 98, 124);
        Add("ENOMEM", 12, 12, 12);
        Add("ENOTSOCK", 88, 38, 10038);
        Add("ESTRPIPE", 86, 0, 0);
        Add("EMLINK", 31, 31, 31);
        Add("ERANGE", 34, 34, 34);
        Add("ELIBEXEC", 83, 0, 0);
        Add("EL3HLT", 46, 0, 0);
        Add("ECONNRESET", 104, 54, 10054);
        Add("EADDRINUSE", 98, 48, 10048);
        Add("EOPNOTSUPP", 95, 102, 10045);
        Add("EREMCHG", 78, 0, 0);
        Add("EAGAIN", 11, 35, 11);
        Add("ENAMETOOLONG", 36, 63, 38);
        Add("ENOTTY", 25, 25, 25);
        Add("ERESTART", 85, 0, 0);
        Add("ESOCKTNOSUPPORT", 94, 44, 10044);
        Add("ETIME", 62, 101, 137);
        Add("EBFONT", 59, 0, 0);
        Add("EDEADLOCK", 35, 0, 36);
        Add("ETOOMANYREFS", 109, 59, 10059);
        Add("EMFILE", 24, 24, 24);
        Add("ETXTBSY", 26, 26, 139);
        Add("EINPROGRESS", 115, 36, 10036);
        Add("ENXIO", 6, 6, 6);
        Add("ENOPKG", 65, 0, 0);
        Add("WSAEHOSTDOWN", 0, 0, 10064);
        Add("WSAENETDOWN", 0, 0, 10050);
        Add("WSAENOTSOCK", 0, 0, 10038);
        Add("WSAEHOSTUNREACH", 0, 0, 10065);
        Add("WSAELOOP", 0, 0, 10062);
        Add("WSAEMFILE", 0, 0, 10024);
        Add("WSAESTALE", 0, 0, 10070);
        Add("WSAVERNOTSUPPORTED", 0, 0, 10092);
        Add("WSAENETUNREACH", 0, 0, 10051);
        Add("WSAEPROCLIM", 0, 0, 10067);
        Add("WSAEFAULT", 0, 0, 10014);
        Add("WSANOTINITIALISED", 0, 0, 10093);
        Add("WSAEUSERS", 0, 0, 10068);
        Add("WSAENOPROTOOPT", 0, 0, 10042);
        Add("WSAECONNABORTED", 0, 0, 10053);
        Add("WSAENAMETOOLONG", 0, 0, 10063);
        Add("WSAENOTEMPTY", 0, 0, 10066);
        Add("WSAESHUTDOWN", 0, 0, 10058);
        Add("WSAEAFNOSUPPORT", 0, 0, 10047);
        Add("WSAETOOMANYREFS", 0, 0, 10059);
        Add("WSAEACCES", 0, 0, 10013);
        Add("WSABASEERR", 0, 0, 10000);
        Add("WSAEMSGSIZE", 0, 0, 10040);
        Add("WSAEBADF", 0, 0, 10009);
        Add("WSAECONNRESET", 0, 0, 10054);
        Add("WSAETIMEDOUT", 0, 0, 10060);
        Add("WSAENOBUFS", 0, 0, 10055);
        Add("WSAEDISCON", 0, 0, 10101);
        Add("WSAEINTR", 0, 0, 10004);
        Add("WSAEPROTOTYPE", 0, 0, 10041);
        Add("WSAEADDRINUSE", 0, 0, 10048);
        Add("WSAEADDRNOTAVAIL", 0, 0, 10049);
        Add("WSAEALREADY", 0, 0, 10037);
        Add("WSAEPROTONOSUPPORT", 0, 0, 10043);
        Add("WSASYSNOTREADY", 0, 0, 10091);
        Add("WSAEWOULDBLOCK", 0, 0, 10035);
        Add("WSAEPFNOSUPPORT", 0, 0, 10046);
        Add("WSAEOPNOTSUPP", 0, 0, 10045);
        Add("WSAEISCONN", 0, 0, 10056);
        Add("WSAEDQUOT", 0, 0, 10069);
        Add("WSAENOTCONN", 0, 0, 10057);
        Add("WSAEREMOTE", 0, 0, 10071);
        Add("WSAEINVAL", 0, 0, 10022);
        Add("WSAEINPROGRESS", 0, 0, 10036);
        Add("WSAESOCKTNOSUPPORT", 0, 0, 10044);
        Add("WSAEDESTADDRREQ", 0, 0, 10039);
        Add("WSAECONNREFUSED", 0, 0, 10061);
        Add("WSAENETRESET", 0, 0, 10052);
        Add("ENOMEDIUM", 123, 0, 0);
        Add("EMEDIUMTYPE", 124, 0, 0);
        Add("ECANCELED", 125, 89, 105);
        Add("ENOKEY", 126, 0, 0);
        Add("EHWPOISON", 133, 0, 0, 14);
        Add("EKEYEXPIRED", 127, 0, 0);
        Add("EKEYREVOKED", 128, 0, 0);
        Add("EKEYREJECTED", 129, 0, 0);
        Add("EOWNERDEAD", 130, 105, 133);
        Add("ENOTRECOVERABLE", 131, 104, 127);
        Add("ERFKILL", 132, 0, 0);
        Add("ENOTSUP", 95, 45, 129);
        Add("EAUTH", 0, 80, 0);
        Add("EBADARCH", 0, 86, 0);
        Add("EBADEXEC", 0, 85, 0);
        Add("EBADMACHO", 0, 88, 0);
        Add("EBADRPC", 0, 72, 0);
        Add("EDEVERR", 0, 83, 0);
        Add("EFTYPE", 0, 79, 0);
        Add("ENEEDAUTH", 0, 81, 0);
        Add("ENOATTR", 0, 93, 0);
        Add("ENOPOLICY", 0, 103, 0);
        Add("EPROCLIM", 0, 67, 0);
        Add("EPROCUNAVAIL", 0, 76, 0);
        Add("EPROGMISMATCH", 0, 75, 0);
        Add("EPROGUNAVAIL", 0, 74, 0);
        Add("EPWROFF", 0, 82, 0);
        Add("ERPCMISMATCH", 0, 73, 0);
        Add("ESHLIBVERS", 0, 87, 0);
        Add("EQFULL", 0, 106, 0, 11);
        return attributes;
    }
}
