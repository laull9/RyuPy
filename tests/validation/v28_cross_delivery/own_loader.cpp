// Test-only own-child Windows loader receipt. Never attaches to an existing process.
// Debug descendants of only this freshly created process. No elevation or privilege change.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <filesystem>
#include <fstream>
#include <string>
#include <set>
#include <vector>
#include <iostream>
static std::string utf8(const std::wstring& s) {
    if (s.empty()) return {};
    int n=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s.data(),(int)s.size(),nullptr,0,nullptr,nullptr);
    if(n<=0)return "<invalid-path>";
    std::string out(n,'\0');
    if(WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,s.data(),(int)s.size(),out.data(),n,nullptr,nullptr)!=n)return "<invalid-path>";
    for(char& c:out)if(c=='\t'||c=='\r'||c=='\n')c='?';
    return out;
}
static std::wstring quote(const std::wstring& s) {
    std::wstring r=L"\"";size_t slash=0;
    for(wchar_t c:s){
        if(c==L'\\'){++slash;continue;}
        if(c==L'"'){r.append(slash*2+1,L'\\');r+=c;}
        else {r.append(slash,L'\\');r+=c;}
        slash=0;
    }
    r.append(slash*2,L'\\');r+=L'"';return r;
}
static std::string path_from(HANDLE h) {
    if(!h||h==INVALID_HANDLE_VALUE)return "<no-file-handle>";
    std::vector<wchar_t> buf(32768);
    DWORD n=GetFinalPathNameByHandleW(h,buf.data(),(DWORD)buf.size(),FILE_NAME_NORMALIZED|VOLUME_NAME_DOS);
    if(!n||n>=buf.size())return "<path-error-"+std::to_string(GetLastError())+">";
    return utf8(std::wstring(buf.data(),n));
}
static HANDLE inherit(DWORD which) {
    HANDLE h=GetStdHandle(which),out=nullptr;
    if(h&&h!=INVALID_HANDLE_VALUE&&DuplicateHandle(GetCurrentProcess(),h,GetCurrentProcess(),&out,0,TRUE,DUPLICATE_SAME_ACCESS))return out;
    return nullptr;
}
int wmain(int argc,wchar_t**argv){
    if(argc<3)return 125;
    std::ofstream trace(std::filesystem::path(argv[1]),std::ios::binary);
    if(!trace)return 125;
    auto error=[&](const char* where){trace<<"0\tERROR\t"<<where<<":"<<GetLastError()<<"\n";trace.flush();return 125;};
    std::wstring cmd;
    for(int i=2;i<argc;i++){if(!cmd.empty())cmd+=L' ';cmd+=quote(argv[i]);}
    std::vector<wchar_t> mutable_cmd(cmd.begin(),cmd.end());mutable_cmd.push_back(L'\0');
    STARTUPINFOW si{};si.cb=sizeof(si);si.dwFlags=STARTF_USESTDHANDLES;
    si.hStdInput=inherit(STD_INPUT_HANDLE);si.hStdOutput=inherit(STD_OUTPUT_HANDLE);si.hStdError=inherit(STD_ERROR_HANDLE);
    if(!si.hStdInput){SECURITY_ATTRIBUTES sa{sizeof(sa),nullptr,TRUE};si.hStdInput=CreateFileW(L"NUL",GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE,&sa,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);if(si.hStdInput==INVALID_HANDLE_VALUE)si.hStdInput=nullptr;}
    if(!si.hStdInput||!si.hStdOutput||!si.hStdError)return error("DuplicateHandle");
    PROCESS_INFORMATION pi{};
    BOOL ok=CreateProcessW(argv[2],mutable_cmd.data(),nullptr,nullptr,TRUE,DEBUG_PROCESS|CREATE_UNICODE_ENVIRONMENT,nullptr,nullptr,&si,&pi);
    DWORD failure=GetLastError();
    CloseHandle(si.hStdInput);CloseHandle(si.hStdOutput);CloseHandle(si.hStdError);
    if(!ok){SetLastError(failure);return error("CreateProcessW");}
    trace<<pi.dwProcessId<<"\tROOT\t"<<utf8(argv[2])<<"\n";trace.flush();
    const DWORD root=pi.dwProcessId;CloseHandle(pi.hThread);CloseHandle(pi.hProcess);
    std::set<DWORD> live;std::set<DWORD> initial_break;
    DWORD root_result=125;bool root_exit=false;int events=0;
    do {
        DEBUG_EVENT e{};
        if(!WaitForDebugEvent(&e,INFINITE))return error("WaitForDebugEvent");
        DWORD cont=DBG_CONTINUE;
        switch(e.dwDebugEventCode){
          case CREATE_PROCESS_DEBUG_EVENT:
            live.insert(e.dwProcessId);
            trace<<e.dwProcessId<<"\tCREATE\t"<<path_from(e.u.CreateProcessInfo.hFile)<<"\n";
            if(e.u.CreateProcessInfo.hFile)CloseHandle(e.u.CreateProcessInfo.hFile);
            break;
          case LOAD_DLL_DEBUG_EVENT:
            trace<<e.dwProcessId<<"\tLOAD\t"<<path_from(e.u.LoadDll.hFile)<<"\n";
            if(e.u.LoadDll.hFile)CloseHandle(e.u.LoadDll.hFile);
            break;
          case EXIT_PROCESS_DEBUG_EVENT:
            trace<<e.dwProcessId<<"\tEXIT\t"<<e.u.ExitProcess.dwExitCode<<"\n";
            if(e.dwProcessId==root){root_exit=true;root_result=e.u.ExitProcess.dwExitCode;}
            live.erase(e.dwProcessId);
            break;
          case EXCEPTION_DEBUG_EVENT:
            // Only the OS attach/start breakpoint, once per newly followed process.
            if(e.u.Exception.ExceptionRecord.ExceptionCode==EXCEPTION_BREAKPOINT&&e.u.Exception.dwFirstChance&&initial_break.insert(e.dwProcessId).second)cont=DBG_CONTINUE;
            else cont=DBG_EXCEPTION_NOT_HANDLED;
            break;
          default:break;
        }
        trace.flush();
        if(!ContinueDebugEvent(e.dwProcessId,e.dwThreadId,cont))return error("ContinueDebugEvent");
        if(++events>100000){SetLastError(ERROR_BUFFER_OVERFLOW);return error("event budget");}
    }while(!root_exit||!live.empty());
    trace<<"0\tCOMPLETE\t"<<events<<"\n";trace.flush();
    return (int)root_result;
}
