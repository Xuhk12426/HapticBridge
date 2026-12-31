using System.Diagnostics;
using System.Formats.Tar;
using System.IO.Compression;
using System.Net;
using System.Net.Http.Json;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text.Json;
using HapticBridge.Core.Spatial;

// Optional Linux research transport only. No automatic downloads, no
// production model selection, and no real execution by controlled tests.
internal sealed class LiquidPinnedResearchTransport(string archive,string privateStagingRoot,bool nativeQaMcq=false,bool metadataComparator=false,bool nativeNaturalDescription=false):ILiquidResearchTransport
{
    const string Model="LFM3-Audio-2B-Q4_K_M.gguf",Projector="mmproj-LFM3-Audio-2B-F16.gguf";
    const string ModelSha="9A773289BD321ED879CD3A76545F6ACA506E403851A45FB315420AEE45625BE2";
    const string ProjectorSha="BD0FCE0670C96E405A753F996701DEE6568BC6A1318A80091D74FB58F7510D79";
    const string ArchiveSha="20BC773E5520FD593DF1CD7F51D9845F4B7E565296FBDA940DB739727358BA83";
    private readonly HttpClient client=new(new HttpClientHandler{UseProxy=false,AllowAutoRedirect=false})
    {Timeout=TimeSpan.FromMinutes(2),MaxResponseContentBufferSize=65536};
    private Process? process;private string? staging;private string? modelPath,projectorPath;private int listenPort;
    public long PeakBytes {get;private set;}
    public ProfilerWorkerMetrics? LastMetrics {get;private set;}
    public long LoadMilliseconds {get;private set;}
    public bool Exited {get;private set;}
    private void Sample()
    {
        try{if(process is {HasExited:false} p){p.Refresh();PeakBytes=Math.Max(PeakBytes,p.PeakWorkingSet64);}}
        catch(InvalidOperationException){}
    }
    private static async Task<FileStream> Verified(string path,string digest,CancellationToken stop)
    {
        path=Path.GetFullPath(path);var f=Files.OpenScopedRead(Path.GetDirectoryName(path)!,path);
        try
        {
            if(Convert.ToHexString(await SHA256.HashDataAsync(f,stop))!=digest)throw new InvalidDataException("Pinned research asset hash mismatch");
            f.Position=0;return f;
        }
        catch{f.Dispose();throw;}
    }
    // Linux socket inode -> exact child PID descriptor. A successful HTTP
    // health check or shared key alone is not proof of the local listener.
    internal static bool OwnsListener(int pid,int port)
    {
        if(!OperatingSystem.IsLinux()||pid<=0||port is <=0 or >65535)return false;
        try
        {
            string endpoint="0100007F:"+port.ToString("X4",System.Globalization.CultureInfo.InvariantCulture);
            var inodes=File.ReadLines("/proc/net/tcp").Skip(1).Select(l=>l.Split((char[]?)null,StringSplitOptions.RemoveEmptyEntries))
                .Where(v=>v.Length>9&&v[1]==endpoint&&v[3]=="0A").Select(v=>v[9]).Distinct(StringComparer.Ordinal).ToArray();
            if(inodes.Length!=1||inodes[0]=="0")return false;
            return new DirectoryInfo("/proc/"+pid+"/fd").EnumerateFileSystemInfos().Any(f=>f.LinkTarget=="socket:["+inodes[0]+"]");
        }
        catch(Exception e) when(e is IOException or UnauthorizedAccessException or ArgumentException){return false;}
    }
    private void RequirePeer()
    {
        if(process is not {HasExited:false} p||!OwnsListener(p.Id,listenPort))throw new IOException("Native worker does not own the exact loopback listener");
    }
    private static void RequireImmutablePath(string path)
    {
        if(!OperatingSystem.IsLinux())throw new PlatformNotSupportedException("Linux research only");
        if((File.GetUnixFileMode(path)&(UnixFileMode.GroupWrite|UnixFileMode.OtherWrite))!=0)
            throw new IOException("Research model package must be outside shared writable paths");
    }
    private void VerifyModelFiles(CancellationToken stop)
    {
        if(modelPath==null||!metadataComparator&&projectorPath==null)throw new IOException("Native model package unavailable");
        stop.ThrowIfCancellationRequested();
        foreach(var item in metadataComparator?new[]{(modelPath,LocalWorker.Digest)}:new[]{(modelPath,ModelSha),(projectorPath!,ProjectorSha)})
        {
            RequireImmutablePath(item.Item1);
            using var stream=Files.OpenScopedRead(Path.GetDirectoryName(item.Item1)!,item.Item1);
            using var hash=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);byte[] buffer=new byte[1024*1024];int read;
            while((read=stream.Read(buffer))>0){stop.ThrowIfCancellationRequested();hash.AppendData(buffer,0,read);}
            if(Convert.ToHexString(hash.GetHashAndReset())!=item.Item2)throw new InvalidDataException("Pinned native model changed");
            stop.ThrowIfCancellationRequested();
        }
    }
    public void ValidateCommit(CancellationToken stop){RequirePeer();VerifyModelFiles(stop);}
    public async Task Start(string directory,CancellationToken stop)
    {
        if(!OperatingSystem.IsLinux()||!Environment.Is64BitProcess||process!=null)throw new PlatformNotSupportedException("Explicit Linux research transport only");
        var clock=Stopwatch.StartNew();
        var assets=Files.PlainDirectory(directory);
        var model=Path.Combine(assets,metadataComparator?LocalWorker.Model:Model);var projector=Path.Combine(assets,Projector);
        RequireImmutablePath(assets);RequireImmutablePath(model);if(!metadataComparator)RequireImmutablePath(projector);modelPath=model;projectorPath=metadataComparator?null:projector;
        // Assets must remain on the controlled immutable package snapshot.
        await using var modelCheck=await Verified(model,metadataComparator?LocalWorker.Digest:ModelSha,stop);
        await using var projectorCheck=metadataComparator?null:await Verified(projector,ProjectorSha,stop);
        await using var archiveCheck=await Verified(archive,ArchiveSha,stop);
        var root=Files.PlainDirectory(privateStagingRoot);
        if((File.GetUnixFileMode(root)&(UnixFileMode.GroupRead|UnixFileMode.GroupWrite|UnixFileMode.GroupExecute|UnixFileMode.OtherRead|UnixFileMode.OtherWrite|UnixFileMode.OtherExecute))!=0)
            throw new IOException("Private research staging root required");
        staging=Path.Combine(root,"worker-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(staging,UnixFileMode.UserRead|UnixFileMode.UserWrite|UnixFileMode.UserExecute);
        using(var gz=new GZipStream(archiveCheck,CompressionMode.Decompress,leaveOpen:true))TarFile.ExtractToDirectory(gz,staging,overwriteFiles:false);
        string exe=Path.Combine(staging,"llama-b13368","llama-server");
        if(!File.Exists(exe))throw new IOException("Unexpected pinned llama archive layout");
        int port;using(var socket=new TcpListener(IPAddress.Loopback,0)){socket.Start();port=((IPEndPoint)socket.LocalEndpoint).Port;}
        listenPort=port;string key=Convert.ToHexString(RandomNumberGenerator.GetBytes(32));
        client.BaseAddress=new($"http://127.0.0.1:{port}/");client.DefaultRequestHeaders.Authorization=new("Bearer",key);
        var launch=new ProcessStartInfo(exe){UseShellExecute=false,WorkingDirectory=Path.GetDirectoryName(exe)!,RedirectStandardError=true,RedirectStandardOutput=true};
        foreach(var env in launch.Environment.Keys.ToArray())
            if(env.StartsWith("LLAMA_",StringComparison.OrdinalIgnoreCase)||env.StartsWith("GGML_",StringComparison.OrdinalIgnoreCase)||env is "LD_PRELOAD" or "LD_LIBRARY_PATH")launch.Environment.Remove(env);
        launch.Environment["LLAMA_API_KEY"]=key;launch.Environment["LD_LIBRARY_PATH"]=launch.WorkingDirectory;
        foreach(var arg in metadataComparator?new[]{"--reasoning","off"}:new[]{"--mmproj",projector,"--no-mmproj-offload"})launch.ArgumentList.Add(arg);
        foreach(var arg in new[]{"-m",model,"--device","none","--gpu-layers","0",
            "--threads","4","--threads-batch","4","--ctx-size","16384","--parallel","1","--host","127.0.0.1","--port",port.ToString(System.Globalization.CultureInfo.InvariantCulture),
            "--log-disable","--no-webui","--no-warmup"})launch.ArgumentList.Add(arg);
        process=Process.Start(launch)??throw new IOException("Cannot start pinned Liquid research process");
        process.BeginErrorReadLine();process.BeginOutputReadLine(); // drain, never retain private prompt or audio logs
        for(int i=0;i<600;i++)
        {
            stop.ThrowIfCancellationRequested();if(process.HasExited)throw new IOException($"Pinned Liquid exited {process.ExitCode}");Sample();
            try
            {
                using var r=await client.GetAsync("health",stop);
                if(r.IsSuccessStatusCode)
                {
                    RequirePeer();
                    using var props=await client.GetAsync("props",stop);props.EnsureSuccessStatusCode();
                    using var result=JsonDocument.Parse(await props.Content.ReadAsStringAsync(stop));
                    if(!metadataComparator&&(!result.RootElement.TryGetProperty("modalities",out var modes)||!modes.TryGetProperty("audio",out var audio)||audio.ValueKind!=JsonValueKind.True))
                        throw new InvalidDataException("Pinned worker does not advertise native audio input");
                    RequirePeer();VerifyModelFiles(stop);LoadMilliseconds=clock.ElapsedMilliseconds;return;
                }
            }
            catch(HttpRequestException){}
            await Task.Delay(200,stop);
        }
        throw new TimeoutException("Pinned Liquid worker startup timed out");
    }
    public Task<LiquidFinal> Complete(string prompt,byte[]? semanticWave,CancellationToken stop)=>
        CompleteCore(prompt,semanticWave,nativeNaturalDescription,stop);
    public Task<LiquidFinal> CompleteNatural(string prompt,byte[] semanticWave,CancellationToken stop)=>
        CompleteCore(prompt,semanticWave,true,stop);
    private async Task<LiquidFinal> CompleteCore(string prompt,byte[]? semanticWave,bool natural,CancellationToken stop)
    {
        if(process is not {HasExited:false}||client.BaseAddress is not {Scheme:"http"} uri||
            !IPAddress.TryParse(uri.Host,out var addr)||!IPAddress.IsLoopback(addr)||prompt.Length is <=0 or >60000||
            semanticWave is {Length:>960044}||metadataComparator&&semanticWave!=null||natural&&(metadataComparator||semanticWave==null))throw new IOException("Invalid or unavailable local research worker");
        RequirePeer();LastMetrics=null;var clock=Stopwatch.StartNew();
        const int completionBudget=768;
        var messages=BuildNativeMessages(prompt,semanticWave,nativeQaMcq,metadataComparator,natural);
        // Qwen's documented, already qualified text path uses constrained
        // JSON rather than the native audio final-text protocol. This
        // envelope constrains syntax only; the model still selects its
        // own answer and the common exact choice/host gates remain.
        object body=metadataComparator?new{
            messages=new[]{new{role="system",content="Answer only using the provided measured metadata. Never claim to hear audio. Put your exact answer in the answer field."},
                new{role="user",content=prompt}},temperature=0,max_tokens=completionBudget,
            response_format=new{type="json_object",schema=new{type="object",properties=new{answer=new{type="string"}},required=new[]{"answer"},additionalProperties=false}},
            chat_template_kwargs=new{enable_thinking=false}}:
            new{model=Path.GetFileNameWithoutExtension(Model),messages,temperature=0,max_tokens=completionBudget,reasoning_format="deepseek",stream=false};
        try
        {
            using var response=await client.PostAsJsonAsync("v1/chat/completions",body,stop);
            if(!response.IsSuccessStatusCode)throw new IOException($"Native local completion returned HTTP {(int)response.StatusCode}");
            using var json=JsonDocument.Parse(await response.Content.ReadAsStringAsync(stop));
            RequirePeer();LastMetrics=LocalWorker.ParseMetrics(json.RootElement,clock.Elapsed,completionBudget);Sample();
            var final=ParseFinal(json.RootElement);return metadataComparator?ParseMetadataAnswer(final):final;
        }
        catch(OperationCanceledException ex)when(!stop.IsCancellationRequested){throw new TimeoutException("Native local completion timed out",ex);}
        catch(JsonException){return new(null,null);}
    }
    internal static object[] BuildNativeMessages(string prompt,byte[]? semanticWave,bool nativeQaMcq,bool metadataComparator,bool nativeNaturalDescription)
    {
        if(nativeNaturalDescription&&(metadataComparator||semanticWave==null))throw new InvalidDataException("Native natural description requires audio-only evidence");
        var content=new List<object>();
        if(semanticWave!=null)content.Add(new{type="input_audio",input_audio=new{data=Convert.ToBase64String(semanticWave),format="wav"}});
        content.Add(new{type="text",text=prompt});
        return nativeNaturalDescription?new object[]{new{role="user",content}}:new object[]{
            new{role="system",content=metadataComparator?"Answer only using the provided measured metadata. Do not claim to hear audio; when explicit choices are requested give the exact choice.":nativeQaMcq?
                "Answer the audio-understanding question in text. When explicit choices are requested, give the exact choice. Do not produce audio, transcripts or tool calls.":
                "Respond with final text only using the requested exact control or classification fields. Do not produce audio, transcripts or tool calls."},
            new{role="user",content}};
    }
    internal static LiquidFinal ParseMetadataAnswer(LiquidFinal f)
    {
        if(f.Content==null||f.FinishReason!="stop"||f.CarriesAudioOrTool)return f with {Content=null};
        try
        {
            using var doc=JsonDocument.Parse(f.Content);var e=doc.RootElement;
            if(e.ValueKind!=JsonValueKind.Object||e.EnumerateObject().Count()!=1||!e.TryGetProperty("answer",out var answer)||answer.ValueKind!=JsonValueKind.String)
                return f with {Content=null};
            return f with{Content=answer.GetString()};
        }
        catch(JsonException){return f with {Content=null};}
    }
    internal static LiquidFinal ParseFinal(JsonElement root)
    {
        static bool Unique(JsonElement e)=>e.ValueKind switch
        {
            JsonValueKind.Object=>e.EnumerateObject().Select(p=>p.Name).Distinct(StringComparer.Ordinal).Count()==e.EnumerateObject().Count()&&e.EnumerateObject().All(p=>Unique(p.Value)),
            JsonValueKind.Array=>e.EnumerateArray().All(Unique),
            _=>true
        };
        if(root.ValueKind!=JsonValueKind.Object||!Unique(root)||!root.TryGetProperty("choices",out var choices)||choices.ValueKind!=JsonValueKind.Array||choices.GetArrayLength()!=1)
            return new(null,null);
        var choice=choices[0];
        if(choice.ValueKind!=JsonValueKind.Object||!choice.TryGetProperty("message",out var msg)||msg.ValueKind!=JsonValueKind.Object||
            msg.TryGetProperty("role",out var role)&&(role.ValueKind!=JsonValueKind.String||role.GetString()!="assistant"))return new(null,null);
        string? Text(JsonElement e,string name)=>e.TryGetProperty(name,out var v)&&v.ValueKind==JsonValueKind.String?v.GetString():null;
        bool Present(string name)=>msg.TryGetProperty(name,out var v)&&v.ValueKind!=JsonValueKind.Null&&!(v.ValueKind==JsonValueKind.Array&&v.GetArrayLength()==0);
        // llama.cpp separated reasoning_content is not final answer, never
        // concatenate, parse or retain it. Only final content is handed off.
        return new(Text(msg,"content"),Text(choice,"finish_reason"),Present("audio")||Present("tool_calls")||Present("function_call"));
    }
    public async ValueTask DisposeAsync()
    {
        client.Dispose();var running=Interlocked.Exchange(ref process,null);
        try
        {
            if(running!=null)
            {
                if(!running.HasExited)running.Kill(true);
                await running.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(10));
                Exited=running.HasExited;running.Dispose();
                if(!Exited)throw new IOException("Native research worker exit unverified");
            }
            else Exited=true;
        }
        finally{if(Exited&&staging!=null)Directory.Delete(staging,true);}
    }
}
