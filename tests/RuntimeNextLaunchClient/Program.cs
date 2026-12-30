// Portable controlled-stream/host-protocol integration. Native Windows pipe
// and the actual Mono game client are a distinct qualification requirement.
using HapticBridge.AuthorizedUnity;
using HapticBridge.AuthorizedLegacy;
using HapticBridge.Core.Spatial;
using System.Text;
using System.Text.Json;
using System.IO.Pipes;

static class Tests
{
    const string Request="1234567890abcdef1234567890abcdef",Token="abcdef1234567890abcdef1234567890";
    const int Pid=1234;
    const long Created=134432100000000000;
    static void Check(bool b,string message){if(!b)throw new Exception(message);}
    static async Task Wait(Func<bool> predicate,string message,int ms=2000)
    {
        var sw=System.Diagnostics.Stopwatch.StartNew();
        while(!predicate()&&sw.ElapsedMilliseconds<ms)await Task.Delay(5);
        Check(predicate(),message);
    }
    static string Json(string request=Request,string token=Token,string? session=null,string policy="ObserveOnly",int pid=Pid,long created=Created)
        =>JsonSerializer.Serialize(new RuntimeLaunchReply(1,request,token,session,pid,created,policy));
    static MemoryStream Frame(string text)
    {
        var stream=new MemoryStream();RuntimeNextLaunchClient.WriteFrame(stream,text);stream.Position=0;return stream;
    }
    static void Reject(string text)
    {
        int paths=0;
        try{RuntimeNextLaunchClient.ReadGrant(Frame(text),Request,Pid,Created,_=>{paths++;return "should-not-resolve";});}
        catch(InvalidDataException){Check(paths==0,"Invalid reply resolved a path");return;}
        throw new Exception("Accepted invalid reply "+text);
    }
    static void Parser()
    {
        var observe=RuntimeNextLaunchClient.ReadGrant(Frame(Json()),Request,Pid,Created,t=>"/private/"+t+".jsonl");
        Check(observe.FeedToken==Token&&observe.SessionNonce==null&&observe.Policy=="ObserveOnly"&&observe.Pid==Pid,"Observe-only grant");
        var partial=RuntimeNextLaunchClient.ReadGrant(Frame(Json(session:Request,policy:"PartialIsolated")),Request,Pid,Created,t=>t);
        Check(partial.Policy=="PartialIsolated"&&partial.SessionNonce==Request,"Partial grant");
        Reject(Json(request:Token));Reject(Json(token:"../escaped"));Reject(Json(pid:Pid+1));Reject(Json(created:Created+1));
        Reject(Json(session:Token));Reject(Json(policy:"PartialIsolated"));Reject(Json(policy:"CompleteExporter"));
        Reject(Json().Replace("\"Version\":1","\"Version\":2"));
        Reject(Json().Replace("\"Version\":1","\"Version\":01"));
        Reject(Json().Replace("\"Version\":1","\"Version\":1.0"));
        Reject(Json().Replace("\"Version\":1","\"Version\":1e0"));
        Reject(Json().Replace("\"Version\":1","\"Version\":1,\"Version\":1"));
        Reject(Json().Replace("\"Version\":1","\"Extra\":1"));
        Reject(Json().Replace("\"Version\":1", "\"Vers\\u0069on\":1"));
        Reject(Json().Replace(Token,Token.ToUpperInvariant()));
        Reject(Json()+"{}");
        Reject(Json().Replace("\"Policy\":\"ObserveOnly\"","\"Policy\":{}"));
        Reject(Json().Replace("\"SessionNonce\":null","\"SessionNonce\":\"null\""));
        foreach(var bytes in new[]{new byte[0],new byte[]{1,0,0,0},new byte[]{1,4,0,0},new byte[]{255,255,255,255},new byte[]{10,0,0,0,123,125},new byte[]{2,0,0,0,255,255}})
        {
            try{RuntimeNextLaunchClient.ReadFrame(new MemoryStream(bytes));throw new Exception("Accepted corrupt frame");}
            catch(IOException){}catch(InvalidDataException){}
        }
        Console.WriteLine("Strict parser: PASS");
    }
    static void Paths()
    {
        string root=Path.Combine(Path.GetTempPath(),"hb-next-launch-client-"+Guid.NewGuid().ToString("N"));
        string feeds=Path.Combine(root,"HapticBridge","SpatialPrototype","runtime-handoff-v1","feeds");
        Directory.CreateDirectory(feeds);
        try{
            string target=RuntimeNextLaunchClient.FixedFeedPath(root,Token,false);
            Check(target==Path.Combine(feeds,Token+".jsonl")&&!File.Exists(target),"Fixed path created a file");
            void Invalid(Action action){try{action();throw new Exception("Accepted unsafe path");}catch(IOException){}catch(InvalidDataException){}}
            Invalid(()=>RuntimeNextLaunchClient.FixedFeedPath(root,"../escaped",false));
            Invalid(()=>RuntimeNextLaunchClient.FixedFeedPath(Path.Combine(root,"..",Path.GetFileName(root)),Token,false));
            File.WriteAllText(target,"foreign");Invalid(()=>RuntimeNextLaunchClient.FixedFeedPath(root,Token,false));
            Check(File.ReadAllText(target)=="foreign","Changed existing feed");File.Delete(target);
            if(OperatingSystem.IsLinux()){
                File.CreateSymbolicLink(target,Path.Combine(root,"missing"));
                Invalid(()=>RuntimeNextLaunchClient.FixedFeedPath(root,Token,false));File.Delete(target);
                Directory.Delete(feeds);string outside=Path.Combine(root,"outside");Directory.CreateDirectory(outside);
                Directory.CreateSymbolicLink(feeds,outside);
                Invalid(()=>RuntimeNextLaunchClient.FixedFeedPath(root,Token,false));Check(!Directory.EnumerateFiles(outside).Any(),"Wrote linked path");
                Directory.Delete(feeds);
            }
        }finally{Directory.Delete(root,true);}
        Console.WriteLine("Fixed path/no file creation: PASS");
    }
    // Async controlled duplex tests, arbitrary small fragmented chunks,
    // server EOF or extra byte, and client-disposal unblocks waiters.
    sealed class Duplex : Stream
    {
        readonly object gate=new();
        readonly MemoryStream writes=new();
        readonly Queue<byte> input=new();
        TaskCompletionSource<bool> signal=NewSignal();
        bool closed,eof;
        static TaskCompletionSource<bool> NewSignal()=>new(TaskCreationOptions.RunContinuationsAsynchronously);
        void Wake(){signal.TrySetResult(true);signal=NewSignal();}
        public byte[] Written{get{lock(gate)return writes.ToArray();}}
        public bool Closed{get{lock(gate)return closed;}}
        public void Send(byte[] data){lock(gate){foreach(byte b in data)input.Enqueue(b);Wake();}}
        public void ServerEof(){lock(gate){eof=true;Wake();}}
        public override async Task<int> ReadAsync(byte[] buffer,int offset,int count,CancellationToken cancellationToken)
        {
            while(true)
            {
                Task wait;
                lock(gate){
                    if(closed)throw new ObjectDisposedException("controlled pipe");
                    if(input.Count>0){int n=Math.Min(Math.Min(count,input.Count),3);for(int i=0;i<n;i++)buffer[offset+i]=input.Dequeue();return n;}
                    if(eof)return 0;wait=signal.Task;
                }
                await wait.WaitAsync(cancellationToken);
            }
        }
        public override Task WriteAsync(byte[] buffer,int offset,int count,CancellationToken cancellationToken)
        {lock(gate){if(closed)throw new ObjectDisposedException("controlled pipe");writes.Write(buffer,offset,count);return Task.CompletedTask;}}
        public override Task FlushAsync(CancellationToken c)=>Task.CompletedTask;
        protected override void Dispose(bool disposing){lock(gate){closed=true;Wake();}base.Dispose(disposing);}
        public override bool CanRead=>true;public override bool CanSeek=>false;public override bool CanWrite=>true;
        public override long Length=>throw new NotSupportedException();public override long Position{get=>throw new NotSupportedException();set=>throw new NotSupportedException();}
        public override void Flush(){} public override int Read(byte[] b,int o,int n)=>throw new NotSupportedException();
        public override long Seek(long o,SeekOrigin s)=>throw new NotSupportedException();public override void SetLength(long n)=>throw new NotSupportedException();
        public override void Write(byte[] b,int o,int n)=>throw new NotSupportedException();
    }
    static async Task<string> RequestFrom(Duplex pipe)
    {
        await Wait(()=>pipe.Written.Length>=4,"Request prefix absent");
        await Wait(()=>{var b=pipe.Written;return b.Length==4+BitConverter.ToInt32(b,0);},"Incomplete client request");
        string? nonce=await RuntimeNextLaunchProtocol.ReadRequest(new MemoryStream(pipe.Written),CancellationToken.None);
        Check(nonce!=null&&RuntimeNextLaunchClient.Token(nonce),"Production host rejected request");
        return nonce!;
    }
    static async Task<byte[]> ActualGrant(string request,string policy)
    {
        using var bytes=new MemoryStream();
        await RuntimeNextLaunchProtocol.WriteGrant(bytes,new RuntimeLaunchReply(1,request,Token,
            policy=="PartialIsolated"?Token:null,Pid,Created,policy),CancellationToken.None);
        return bytes.ToArray();
    }
    static async Task Controlled()
    {
        foreach(bool extra in new[]{false,true})
        {
            using var pipe=new Duplex();int paths=0;
            using var client=RuntimeNextLaunchClient.StartForTest(()=>pipe,Pid,Created,t=>{Interlocked.Increment(ref paths);return "/private/"+t+".jsonl";},500);
            string nonce=await RequestFrom(pipe);
            Check(!client.TryGetGrant(out _)&&paths==0,"Capture path exposed before grant");
            pipe.Send(await ActualGrant(nonce,extra?"ObserveOnly":"PartialIsolated"));
            await Wait(()=>client.TryGetGrant(out _),"Actual host response rejected");
            Check(paths==1&&client.IsAlive,"Grant not active");
            if(extra)pipe.Send([42]);else pipe.ServerEof();
            await Wait(()=>!client.IsAlive,"EOF/extra byte did not revoke",500);
            Check(!client.TryGetGrant(out _),"Stale grant after disconnect");
        }
        using(var closing=new Duplex())
        using(var release=new ManualResetEventSlim(false))
        using(var entered=new ManualResetEventSlim(false))
        {
            using var client=RuntimeNextLaunchClient.StartForTest(()=>{
                entered.Set();release.Wait();return closing;
            },Pid,Created,t=>throw new Exception("Unexpected path"),500);
            Check(entered.Wait(500),"Background connect did not start");
            client.Dispose();
            Check(!client.Pending&&!client.IsAlive,"Dispose while connecting did not revoke");
            release.Set();
            await Wait(()=>closing.Closed,"Connection arriving after disposal not closed");
            Check(closing.Written.Length==0,"Disposed client issued a request");
        }
        using(var stalled=new Duplex())
        {
            using var client=RuntimeNextLaunchClient.StartForTest(()=>stalled,Pid,Created,t=>throw new Exception("Unexpected path"),100);
            await RequestFrom(stalled);
            await Wait(()=>!client.Pending,"Handshake timeout did not revoke",900);
            Check(!client.TryGetGrant(out _),"Stalled host granted");
            await Wait(()=>stalled.Closed,"Handshake timeout did not close control");
        }
        using(var connected=new Duplex())
        {
            using var client=RuntimeNextLaunchClient.StartForTest(()=>connected,Pid,Created,t=>t,500);
            string nonce=await RequestFrom(connected);
            connected.Send(await ActualGrant(nonce,"ObserveOnly"));
            await Wait(()=>client.IsAlive,"Grant not alive");
            var clock=System.Diagnostics.Stopwatch.StartNew();
            client.Dispose();
            Check(clock.ElapsedMilliseconds<100&&!client.IsAlive&&!client.TryGetGrant(out _),"Dispose waited or exposed stale grant");
            await Wait(()=>connected.Closed,"Dispose did not close the control connection");
        }
        using(var malformed=new Duplex())
        {
            using var client=RuntimeNextLaunchClient.StartForTest(()=>malformed,Pid,Created,t=>throw new Exception("Unexpected path"),500);
            await RequestFrom(malformed);malformed.Send(Frame(Json()).ToArray());
            await Wait(()=>!client.Pending,"Mismatched request nonce accepted");
            Check(!client.TryGetGrant(out _),"Invalid grant exposed");
        }
        if(!OperatingSystem.IsWindows()){
            using var unsupported=RuntimeNextLaunchClient.Start();
            Check(!unsupported.Pending&&!unsupported.IsAlive&&!unsupported.TryGetGrant(out _),"Non-Windows client did not remain dormant");
        }
        Console.WriteLine("Production request/grant + fragmented transport/EOF/revoke/timeout: PASS");
    }
    static async Task OptionalPipe()
    {
        try{
            string name="hb-next-launch-client-test-"+Guid.NewGuid().ToString("N");
            using var server=new NamedPipeServerStream(name,PipeDirection.InOut,1,PipeTransmissionMode.Byte,PipeOptions.Asynchronous);
            using var client=RuntimeNextLaunchClient.StartForTest(()=>{
                var transport=new NamedPipeClientStream(".",name,PipeDirection.InOut,PipeOptions.Asynchronous);
                transport.Connect(500);return transport;
            },Pid,Created,t=>t,1500);
            using var stop=new CancellationTokenSource(TimeSpan.FromSeconds(2));
            await server.WaitForConnectionAsync(stop.Token);
            var nonce=await RuntimeNextLaunchProtocol.ReadRequest(server,stop.Token);
            Check(nonce!=null,"Host pipe request invalid");
            await RuntimeNextLaunchProtocol.WriteGrant(server,new RuntimeLaunchReply(1,nonce!,Token,null,Pid,Created,"ObserveOnly"),stop.Token);
            await Wait(()=>client.IsAlive,"Actual local pipe grant not alive");
            server.Dispose();
            await Wait(()=>!client.IsAlive,"Actual local pipe EOF not revoked");
            Console.WriteLine("Actual portable local pipe: PASS (not Windows native authorization)");
        }catch(Exception e)when(e is PlatformNotSupportedException||e is UnauthorizedAccessException||
            e is System.Net.Sockets.SocketException)
        {Console.WriteLine("Actual portable local pipe unavailable: "+e.GetType().Name+" "+e.Message);}
    }
    static void WriterGate()
    {
        string file=Path.Combine(Path.GetTempPath(),"hb-denied-feed-"+Guid.NewGuid().ToString("N")+".jsonl");
        try{
            bool called=false;
            try{
                using var writer=new LegacyEffectFeed(file,advertiseOwnership:false,verifyOpened:stream=>{
                    called=true;Check(stream.Length==0,"Writer emitted before opened-handle authorization");return false;
                });
                throw new Exception("Rejected opened handle started writer");
            }catch(UnauthorizedAccessException){}
            Check(called&&new FileInfo(file).Length==0,"Denied writer emitted bytes");
        }finally{File.Delete(file);}
        Console.WriteLine("Opened-file writer authorization gate: PASS");
    }
    static async Task Main(){Parser();Paths();WriterGate();await Controlled();await OptionalPipe();}
}
