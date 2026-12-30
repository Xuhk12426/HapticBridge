// Dormant opt-in source client for a future packaged Unity Mono observer.
// No Unity, vendor or BepInEx dependency; compatible with C# 7.3 Mono.
// Never captures audio, creates a file, or changes the game. Host grants
// coordinate a same-user session, not isolation from a malicious same user.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Text;
using System.Threading;
using Microsoft.Win32.SafeHandles;

namespace HapticBridge.AuthorizedUnity
{
    public sealed class RuntimeNextLaunchGrant
    {
        public readonly string FeedPath,FeedToken,SessionNonce,Policy;
        public readonly int Pid;
        public readonly long CreationFileTimeUtc;
        internal RuntimeNextLaunchGrant(string path,string token,string nonce,string policy,int pid,long created)
        {FeedPath=path;FeedToken=token;SessionNonce=nonce;Policy=policy;Pid=pid;CreationFileTimeUtc=created;}
    }

    public sealed class RuntimeNextLaunchClient : IDisposable
    {
        public const string PipeName="HapticBridge.RuntimeNextLaunch.v1";
        const int Maximum=1024,ConnectMilliseconds=500,HandshakeMilliseconds=2000;
        // 0 pending, 1 granted, 2 revoked/disposed. Never reconnect or reuse.
        int state;
        Stream connection;
        RuntimeNextLaunchGrant current;
        public bool Pending{get{return Volatile.Read(ref state)==0;}}
        public bool IsAlive{get{return Volatile.Read(ref state)==1;}}
        public bool TryGetGrant(out RuntimeNextLaunchGrant grant)
        {
            grant=Volatile.Read(ref current);
            if(grant!=null&&IsAlive)return true;
            grant=null;return false;
        }

        // Call once at normal plugin startup; Windows x64 only. Nothing is
        // written and no caller thread waits for a host, file or named pipe.
        public static RuntimeNextLaunchClient Start()
        {
            var client=new RuntimeNextLaunchClient();
            if(Environment.OSVersion.Platform!=PlatformID.Win32NT||!Environment.Is64BitProcess)
            {client.Dispose();return client;}
            client.Begin(delegate {
                int pid;long created;GetIdentity(out pid,out created);
                var pipe=new NamedPipeClientStream(".",PipeName,PipeDirection.InOut,PipeOptions.Asynchronous,
                    TokenImpersonationLevel.Identification);
                try{
                    pipe.Connect(ConnectMilliseconds);
                    if(!SameUserServer(pipe))throw new UnauthorizedAccessException("Unverified local runtime server.");
                    return new Connection(pipe,pid,created,
                        delegate(string token){return FixedFeedPath(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),token,true);},
                        delegate {return SameUserServer(pipe);});
                }catch{pipe.Dispose();throw;}
            },HandshakeMilliseconds);
            return client;
        }
        RuntimeNextLaunchClient(){}
        sealed class Connection
        {
            public readonly Stream Stream;
            public readonly int Pid;
            public readonly long Created;
            public readonly Func<string,string> Path;
            public readonly Func<bool> Verify;
            public Connection(Stream stream,int pid,long created,Func<string,string> path,Func<bool> verify)
            {Stream=stream;Pid=pid;Created=created;Path=path;Verify=verify;}
        }
        // Internal controlled-stream seam; production Start cannot take a
        // pipe name, arbitrary path resolver or a caller-supplied PID.
        internal static RuntimeNextLaunchClient StartForTest(Func<Stream> connect,int pid,long creation,
            Func<string,string> path,int deadlineMilliseconds)
        {
            var client=new RuntimeNextLaunchClient();
            client.Begin(()=>new Connection(connect(),pid,creation,path,()=>true),deadlineMilliseconds);
            return client;
        }

        void Begin(Func<Connection> connect,int deadline)
        {
            var background=new Thread(()=>Run(connect,deadline)){IsBackground=true,Name="HapticBridge runtime handoff"};
            try{background.Start();}catch{Revoke();}
        }
        void CancelPending(object unused)
        {
            // Prevent a queued timer callback from revoking a successfully
            // completed handshake. Disposing an async named pipe cancels I/O
            // on a background thread; there is no game-thread Join.
            if(Interlocked.CompareExchange(ref state,2,0)==0)CloseConnection();
        }
        void Run(Func<Connection> connect,int deadline)
        {
            try{
                if(!Pending)return;
                var c=connect();
                Interlocked.Exchange(ref connection,c.Stream);
                if(!Pending)return;
                using(var timer=new Timer(CancelPending,null,deadline,Timeout.Infinite))
                {
                    string request=Guid.NewGuid().ToString("N");
                    WriteFrame(c.Stream,"{\"Version\":1,\"RequestNonce\":\""+request+"\"}");
                    var parsed=ReadGrant(c.Stream,request,c.Pid,c.Created,c.Path);
                    if(!c.Verify()||!Pending)return;
                    Volatile.Write(ref current,parsed);
                    if(Interlocked.CompareExchange(ref state,1,0)!=0)return;
                }
                // No commands after authorization. EOF, even one byte, I/O
                // failure, timeout/cancel by host or process shutdown revoke.
                // Never poll file freshness as a substitute for pipe lifetime.
                var byteBuffer=new byte[1];
                c.Stream.ReadAsync(byteBuffer,0,1).GetAwaiter().GetResult();
            }
            // No exception in the optional plugin's background handoff may
            // escape and terminate an otherwise healthy game process.
            catch(Exception){}
            finally{Revoke();CloseConnection();}
        }
        void Revoke()
        {
            Interlocked.Exchange(ref state,2);
            Interlocked.Exchange(ref current,null);
        }
        void CloseConnection()
        {
            var old=Interlocked.Exchange(ref connection,null);
            if(old!=null)try{old.Dispose();}catch(Exception){}
        }
        public void Dispose()
        {
            Revoke();
            // Immediate loss of authorization visible to caller; physical
            // close/blocked-read cancellation is independent background work.
            if(Volatile.Read(ref connection)==null)return;
            try{if(ThreadPool.QueueUserWorkItem(_=>CloseConnection()))return;}catch(Exception){}
            try{new Thread(CloseConnection){IsBackground=true}.Start();}catch(Exception){}
        }

        internal static bool Token(string s)
        {
            if(s==null||s.Length!=32)return false;
            foreach(char c in s)if(!(c>='0'&&c<='9'||c>='a'&&c<='f'))return false;
            return true;
        }
        static readonly UTF8Encoding StrictUtf8=new UTF8Encoding(false,true);
        static void ReadExactly(Stream input,byte[] bytes)
        {
            int n=0;
            while(n<bytes.Length)
            {
                int read=input.ReadAsync(bytes,n,bytes.Length-n).GetAwaiter().GetResult();
                if(read<=0)throw new EndOfStreamException("Incomplete handoff frame.");
                n+=read;
            }
        }
        internal static void WriteFrame(Stream stream,string text)
        {
            byte[] body=StrictUtf8.GetBytes(text);if(body.Length<2||body.Length>Maximum)throw new InvalidDataException("Invalid bounded handoff frame.");
            int n=body.Length;
            byte[] header={(byte)n,(byte)(n>>8),(byte)(n>>16),(byte)(n>>24)};
            stream.WriteAsync(header,0,header.Length).GetAwaiter().GetResult();
            stream.WriteAsync(body,0,body.Length).GetAwaiter().GetResult();
            stream.FlushAsync().GetAwaiter().GetResult();
        }
        internal static string ReadFrame(Stream stream)
        {
            byte[] header=new byte[4];ReadExactly(stream,header);
            int size=header[0]|header[1]<<8|header[2]<<16|header[3]<<24;
            if(size<2||size>Maximum)throw new InvalidDataException("Invalid bounded handoff frame.");
            byte[] body=new byte[size];ReadExactly(stream,body);
            try{return StrictUtf8.GetString(body);}catch(DecoderFallbackException){throw new InvalidDataException("Invalid UTF-8 handoff frame.");}
        }
        // The host emits seven fixed fields using unescaped US-ASCII tokens.
        // Deliberately reject nested values, escapes, non-ASCII strings,
        // duplicate/unknown fields, decimals, exponents and leading zeros.
        // We do not accept general JSON or use a heavyweight runtime library.
        sealed class FlatJson
        {
            readonly string text;int index;
            public FlatJson(string text){this.text=text;}
            void White(){while(index<text.Length&&(text[index]==' '||text[index]=='\t'||text[index]=='\r'||text[index]=='\n'))index++;}
            bool Take(char c){White();if(index<text.Length&&text[index]==c){index++;return true;}return false;}
            void Need(char c){if(!Take(c))throw new InvalidDataException("Malformed handoff reply.");}
            string String()
            {
                Need('"');int start=index;
                while(index<text.Length&&text[index]!='"')
                {
                    char c=text[index++];if(c<32||c>126||c=='\\')throw new InvalidDataException("Invalid handoff string.");
                }
                if(index>=text.Length)throw new InvalidDataException("Unterminated handoff string.");
                string value=text.Substring(start,index-start);index++;return value;
            }
            object Value()
            {
                White();
                if(index<text.Length&&text[index]=='"')return String();
                if(index+4<=text.Length&&string.CompareOrdinal(text,index,"null",0,4)==0){index+=4;return null;}
                int start=index;
                if(index>=text.Length||text[index]<'0'||text[index]>'9')throw new InvalidDataException("Invalid handoff value.");
                if(text[index]=='0')index++;
                else while(index<text.Length&&text[index]>='0'&&text[index]<='9')index++;
                if(!long.TryParse(text.Substring(start,index-start),NumberStyles.None,CultureInfo.InvariantCulture,out long number))
                    throw new InvalidDataException("Unbounded handoff number.");
                return number;
            }
            public Dictionary<string,object> Read()
            {
                var values=new Dictionary<string,object>(StringComparer.Ordinal);
                Need('{');
                do{
                    string key=String();Need(':');
                    if(values.Count>=7||values.ContainsKey(key))throw new InvalidDataException("Duplicate or excess handoff fields.");
                    values.Add(key,Value());
                }while(Take(','));
                Need('}');White();
                if(index!=text.Length||values.Count!=7)throw new InvalidDataException("Incomplete/extra handoff fields.");
                return values;
            }
        }
        internal static RuntimeNextLaunchGrant ReadGrant(Stream stream,string expectedNonce,int pid,long created,Func<string,string> path)
        {
            var fields=new FlatJson(ReadFrame(stream)).Read();
            foreach(string key in new[]{"Version","RequestNonce","FeedToken","SessionNonce","Pid","CreationFileTimeUtc","Policy"})
                if(!fields.ContainsKey(key))throw new InvalidDataException("Unknown handoff field.");
            string token=fields["FeedToken"] as string,session=fields["SessionNonce"] as string,policy=fields["Policy"] as string;
            if(!Token(expectedNonce)||pid<=0||created<=0||!(fields["Version"] is long version)||version!=1||
                !(fields["RequestNonce"] is string request)||request!=expectedNonce||!Token(token)||
                !(fields["Pid"] is long actualPid)||actualPid!=pid||
                !(fields["CreationFileTimeUtc"] is long actualCreated)||actualCreated!=created||
                !(policy=="ObserveOnly"&&fields["SessionNonce"]==null||policy=="PartialIsolated"&&Token(session)))
                throw new InvalidDataException("Unexpected handoff grant.");
            string target=path(token);if(string.IsNullOrEmpty(target))throw new InvalidDataException("Unverified feed path.");
            return new RuntimeNextLaunchGrant(target,token,session,policy,pid,created);
        }

        // No arbitrary host path accepted. Every parent must already exist
        // and be non-reparse, because the host creates the fixed root before
        // granting. The feed leaf must not exist: writer must use CreateNew,
        // revalidate and verify its opened handle before writing later.
        internal static string FixedFeedPath(string local,string token,bool windows,bool requireAbsent=true)
        {
            if(!Token(token)||string.IsNullOrEmpty(local)||!Path.IsPathRooted(local)||
                local.StartsWith("\\\\",StringComparison.Ordinal)||local.StartsWith("//",StringComparison.Ordinal))
                throw new InvalidDataException("Invalid local handoff path.");
            if(windows&&(local.Length<3||local[1]!=':'||local[2]!='\\'&&local[2]!='/'))
                throw new InvalidDataException("Handoff path must use a local drive.");
            string full=Path.GetFullPath(local);
            var comparison=windows?StringComparison.OrdinalIgnoreCase:StringComparison.Ordinal;
            if(!string.Equals(full.TrimEnd(Path.DirectorySeparatorChar,Path.AltDirectorySeparatorChar),
                local.TrimEnd(Path.DirectorySeparatorChar,Path.AltDirectorySeparatorChar),comparison))
                throw new InvalidDataException("Noncanonical local handoff path.");
            if(windows&&new DriveInfo(Path.GetPathRoot(full)).DriveType!=DriveType.Fixed)
                throw new InvalidDataException("Handoff path must be fixed local storage.");
            string directory=Path.Combine(full,"HapticBridge","SpatialPrototype","runtime-handoff-v1","feeds");
            for(var d=new DirectoryInfo(directory);d!=null;d=d.Parent)
            {
                FileAttributes attrs=File.GetAttributes(d.FullName);
                if((attrs&FileAttributes.Directory)==0||(attrs&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException("Linked/non-directory handoff parent.");
            }
            string target=Path.Combine(directory,token+".jsonl");
            if(windows)
            {
                uint attrs=GetFileAttributes(target);
                if(requireAbsent)
                {
                    if(attrs!=uint.MaxValue||Marshal.GetLastWin32Error()!=2)throw new InvalidDataException("Feed path already exists or is inaccessible.");
                }
                else if(attrs==uint.MaxValue||((FileAttributes)attrs&(FileAttributes.ReparsePoint|FileAttributes.Directory))!=0)
                    throw new InvalidDataException("Invalid opened feed path.");
            }
            else if(requireAbsent)
            {
                try{File.GetAttributes(target);throw new InvalidDataException("Feed path already exists.");}
                catch(FileNotFoundException){}
            }
            return target;
        }

        // Use from an authorization-aware background feed factory, before
        // any file creation and then before the writer can emit bytes. Recheck
        // revocation and actual opened path, rather than trusting a stale
        // directory preflight. This is not a hostile same-user FS sandbox.
        internal bool CanCreateFeed(RuntimeNextLaunchGrant grant)
        {
            try{return IsAlive&&ReferenceEquals(Volatile.Read(ref current),grant)&&
                string.Equals(FixedFeedPath(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),grant.FeedToken,true),
                    grant.FeedPath,StringComparison.OrdinalIgnoreCase)&&IsAlive;}
            catch(Exception){return false;}
        }
        internal bool VerifyOpenedFeed(RuntimeNextLaunchGrant grant,FileStream file)
        {
            try{
                if(!IsAlive||!ReferenceEquals(Volatile.Read(ref current),grant)||
                    !string.Equals(FixedFeedPath(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),grant.FeedToken,true,false),
                        grant.FeedPath,StringComparison.OrdinalIgnoreCase))return false;
                var path=new StringBuilder(32768);
                uint size=GetFinalPathNameByHandle(file.SafeFileHandle,path,(uint)path.Capacity,0);
                if(size==0||size>=path.Capacity)return false;
                string actual=path.ToString();
                if(actual.StartsWith(@"\\?\UNC\",StringComparison.OrdinalIgnoreCase))return false;
                if(actual.StartsWith(@"\\?\",StringComparison.Ordinal))actual=actual.Substring(4);
                return string.Equals(actual,grant.FeedPath,StringComparison.OrdinalIgnoreCase)&&IsAlive;
            }catch(Exception){return false;}
        }

        [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
        [DllImport("kernel32.dll")] static extern uint GetCurrentProcessId();
        [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
        static extern bool GetProcessTimes(IntPtr process,out long creation,out long exit,out long kernel,out long user);
        [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
        static extern bool GetNamedPipeServerProcessId(SafePipeHandle pipe,out uint pid);
        [DllImport("kernel32.dll",SetLastError=true)] static extern IntPtr OpenProcess(uint access,[MarshalAs(UnmanagedType.Bool)]bool inherit,uint pid);
        [DllImport("advapi32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
        static extern bool OpenProcessToken(IntPtr process,uint access,out IntPtr token);
        [DllImport("advapi32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
        static extern bool GetTokenInformation(IntPtr token,int informationClass,IntPtr data,uint size,out uint required);
        [DllImport("advapi32.dll")] [return:MarshalAs(UnmanagedType.Bool)] static extern bool IsValidSid(IntPtr sid);
        [DllImport("advapi32.dll")] [return:MarshalAs(UnmanagedType.Bool)] static extern bool EqualSid(IntPtr first,IntPtr second);
        [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)] static extern bool CloseHandle(IntPtr handle);
        [DllImport("kernel32.dll",SetLastError=true)] static extern uint WaitForSingleObject(IntPtr process,uint ms);
        [DllImport("kernel32.dll",SetLastError=true,CharSet=CharSet.Unicode)] static extern uint GetFileAttributes(string path);
        [DllImport("kernel32.dll",SetLastError=true,CharSet=CharSet.Unicode)]
        static extern uint GetFinalPathNameByHandle(SafeFileHandle file,StringBuilder path,uint capacity,uint flags);
        static void GetIdentity(out int pid,out long created)
        {
            uint currentPid=GetCurrentProcessId();
            if(currentPid==0||currentPid>int.MaxValue||
               !GetProcessTimes(GetCurrentProcess(),out created,out _,out _,out _)||created<=0)
                throw new UnauthorizedAccessException("Cannot verify current Windows process.");
            pid=(int)currentPid;
        }
        // Native TOKEN_USER (class 1), bounded OS-returned buffers. Avoid
        // depending on Mono's WindowsIdentity token ownership/duplication
        // semantics. Both handles stay valid until SID comparison completes.
        static IntPtr TokenUserBuffer(IntPtr token)
        {
            uint size;
            if(GetTokenInformation(token,1,IntPtr.Zero,0,out size)||Marshal.GetLastWin32Error()!=122||
                size<(uint)IntPtr.Size||size>4096)return IntPtr.Zero;
            IntPtr buffer=Marshal.AllocHGlobal((int)size);
            bool accepted=false;
            try{
                accepted=GetTokenInformation(token,1,buffer,size,out uint actual)&&actual>=(uint)IntPtr.Size&&actual<=size;
                return accepted?buffer:IntPtr.Zero;
            }finally{if(!accepted)Marshal.FreeHGlobal(buffer);}
        }
        static bool EqualTokenUsers(IntPtr a,IntPtr b)
        {
            IntPtr first=TokenUserBuffer(a);
            if(first==IntPtr.Zero)return false;
            try{
                IntPtr second=TokenUserBuffer(b);
                if(second==IntPtr.Zero)return false;
                try{
                    IntPtr x=Marshal.ReadIntPtr(first),y=Marshal.ReadIntPtr(second);
                    return x!=IntPtr.Zero&&y!=IntPtr.Zero&&IsValidSid(x)&&IsValidSid(y)&&EqualSid(x,y);
                }finally{Marshal.FreeHGlobal(second);}
            }finally{Marshal.FreeHGlobal(first);}
        }
        static bool SameUserServer(NamedPipeClientStream pipe)
        {
            if(!GetNamedPipeServerProcessId(pipe.SafePipeHandle,out uint pid)||pid==0)return false;
            IntPtr process=OpenProcess(0x1000|0x00100000,false,pid);
            if(process==IntPtr.Zero)return false;
            try{
                if(WaitForSingleObject(process,0)!=258||!OpenProcessToken(process,0x0008,out IntPtr token)||token==IntPtr.Zero)return false;
                try{
                    if(!OpenProcessToken(GetCurrentProcess(),0x0008,out IntPtr own)||own==IntPtr.Zero)return false;
                    try{
                        return EqualTokenUsers(own,token)&&WaitForSingleObject(process,0)==258&&
                            GetNamedPipeServerProcessId(pipe.SafePipeHandle,out uint finalPid)&&finalPid==pid;
                    }finally{CloseHandle(own);}
                }finally{CloseHandle(token);}
            }finally{CloseHandle(process);}
        }
    }
}
