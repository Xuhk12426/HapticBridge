using System.Diagnostics;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;

namespace HapticBridge.Core.Spatial;

// Query-only Windows process verification. No game memory inspection,
// process modification, DRM bypass or DLL loading. Reject a competing
// exact player, and inaccessible processes with the same executable name.
internal static class WindowsRuntimeLaunchProcess
{
    private const uint QueryAndSynchronize=0x1000|0x00100000;
    [DllImport("kernel32.dll",SetLastError=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetNamedPipeClientProcessId(SafePipeHandle pipe,out uint pid);
    [DllImport("kernel32.dll",SetLastError=true)]
    private static extern SafeProcessHandle OpenProcess(uint access,[MarshalAs(UnmanagedType.Bool)] bool inherit,int pid);
    [DllImport("kernel32.dll",SetLastError=true,CharSet=CharSet.Unicode)]
    [return:MarshalAs(UnmanagedType.Bool)]
    private static extern bool QueryFullProcessImageName(SafeProcessHandle process,uint flags,StringBuilder name,ref uint count);
    [DllImport("kernel32.dll",SetLastError=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetProcessTimes(SafeProcessHandle process,out long created,out long exited,out long kernel,out long user);
    [DllImport("kernel32.dll",SetLastError=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    private static extern bool IsWow64Process2(SafeProcessHandle process,out ushort machine,out ushort native);
    [DllImport("kernel32.dll",SetLastError=true)]
    private static extern uint WaitForSingleObject(SafeProcessHandle process,uint timeout);

    internal static bool TryClientPid(NamedPipeServerStream pipe,out int pid)
    {
        pid=0;
        if(!OperatingSystem.IsWindows()||!GetNamedPipeClientProcessId(pipe.SafePipeHandle,out uint value)||value==0||value>int.MaxValue)return false;
        pid=(int)value;return true;
    }
    private static RuntimeLaunchProcess? Read(int pid)
    {
        if(!OperatingSystem.IsWindows()||pid<=0)return null;
        using var handle=OpenProcess(QueryAndSynchronize,false,pid);
        if(handle.IsInvalid||WaitForSingleObject(handle,0)!=258)return null;
        uint size=32768;var path=new StringBuilder((int)size);
        if(!QueryFullProcessImageName(handle,0,path,ref size)||size==0||
            !GetProcessTimes(handle,out long created,out _,out _,out _)||created<=0||
            !IsWow64Process2(handle,out ushort machine,out ushort native)||
            WaitForSingleObject(handle,0)!=258)return null;
        if(machine==0)machine=native;
        string architecture=machine switch {0x8664=>"Windows x64",0x014c=>"Windows x86",0xaa64=>"Windows ARM64",_=>"Unknown"};
        string image=Path.GetFullPath(path.ToString());
        return new(pid,created,image,architecture);
    }
    internal static RuntimeLaunchProcess? Resolve(Game game,int kernelPid)
    {
        if(!OperatingSystem.IsWindows()||game.Folder==null||game.ExecutablePath==null)return null;
        try
        {
            var client=Read(kernelPid);
            if(client==null||client.Architecture!="Windows x64"||
                !string.Equals(client.ExecutablePath,game.ExecutablePath,StringComparison.OrdinalIgnoreCase))return null;
            // Verify opened executable against its approved local scope, not
            // just a string returned by the process query.
            using(var image=Files.OpenScopedRead(game.Folder,client.ExecutablePath,FileShare.ReadWrite|FileShare.Delete)){}
            string target=Path.GetFileNameWithoutExtension(client.ExecutablePath);
            var processes=Process.GetProcesses();
            try
            {
                foreach(var process in processes)
                {
                    if(process.Id==kernelPid)continue;
                    bool sameName;
                    try{sameName=string.Equals(process.ProcessName,target,StringComparison.OrdinalIgnoreCase);}
                    catch(InvalidOperationException){continue;} // process already exited
                    if(!sameName)continue;
                    var other=Read(process.Id);
                    if(other==null||string.Equals(other.ExecutablePath,client.ExecutablePath,StringComparison.OrdinalIgnoreCase))
                        return null;
                }
            }
            finally{foreach(var process in processes)process.Dispose();}
            return Read(kernelPid)==client?client:null;
        }
        catch(Exception error) when(error is IOException or UnauthorizedAccessException or InvalidDataException or
            ArgumentException or InvalidOperationException or System.ComponentModel.Win32Exception or EntryPointNotFoundException)
        {return null;}
    }
}
