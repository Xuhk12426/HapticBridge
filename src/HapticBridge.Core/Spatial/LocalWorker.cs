using System.Diagnostics;
using System.Net;
using System.Net.Http.Json;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text.Json;

namespace HapticBridge.Core.Spatial;

public interface IProfilerWorker : IAsyncDisposable
{
    long PeakBytes {get;}
    Task Start(string directory,CancellationToken stop);
    Task<string> Ask(string system,string evidence,object schema,CancellationToken stop);
}

public sealed class LocalWorker : IProfilerWorker
{
    public const string Model="Qwen3.5-4B-Q4_K_M.gguf";
    public const string Digest="00FE7986FF5F6B463E62455821146049DB6F9313603938A70800D1FB69EF11A4";
    private readonly HttpClient client=new(new HttpClientHandler{UseProxy=false,AllowAutoRedirect=false})
        {Timeout=TimeSpan.FromMinutes(5),MaxResponseContentBufferSize=65536};
    private Process? process;
    private static int workers;
    public static bool Alive=>Volatile.Read(ref workers)>0;
    public long PeakBytes {get;private set;}
    public async Task Start(string directory,CancellationToken stop)
    {
        var root=Files.PlainDirectory(directory);
        string path=Path.Combine(root,Model);
        string exe=Path.Combine(root,OperatingSystem.IsWindows()?"llama-server.exe":"llama-server");
        if(new FileInfo(path) is not {Length:2740937888,LinkTarget:null} || !File.Exists(exe))
            throw new IOException("Install the optional profiler with tools/Install-SpatialProfiler.ps1.");
        if(GC.GetGCMemoryInfo().TotalAvailableMemoryBytes<5_000_000_000 ||
           new DriveInfo(Path.GetPathRoot(root)!).AvailableFreeSpace<128_000_000)
            throw new IOException("Insufficient memory or storage for profiling.");
        await using(var input=File.OpenRead(path))
            if(Convert.ToHexString(await SHA256.HashDataAsync(input,stop))!=Digest)throw new InvalidDataException("Model hash mismatch");
        if(OperatingSystem.IsWindows())
        {
            var hashes=Files.Load<Dictionary<string,string>>(Path.Combine(root,"engine.json"))??throw new IOException("Missing engine manifest");
            foreach(var file in Directory.GetFiles(root).Where(f=>f.EndsWith(".dll",StringComparison.OrdinalIgnoreCase)||f==exe))
            {
                await using var stream=File.OpenRead(file);
                if(!hashes.TryGetValue(Path.GetFileName(file),out var hash)||hash!=Convert.ToHexString(await SHA256.HashDataAsync(stream,stop)))
                    throw new IOException("Engine integrity check failed. Reinstall.");
            }
        }
        int port;
        using(var listener=new TcpListener(IPAddress.Loopback,0)){listener.Start();port=((IPEndPoint)listener.LocalEndpoint).Port;}
        string key=Convert.ToHexString(RandomNumberGenerator.GetBytes(32));
        client.BaseAddress=new Uri($"http://127.0.0.1:{port}/");
        client.DefaultRequestHeaders.Authorization=new("Bearer",key);
        var start=new ProcessStartInfo(exe){WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true,
            RedirectStandardError=true,RedirectStandardOutput=true};
        foreach(var a in new[]{"-m",path,"--host","127.0.0.1","--port",port.ToString(),"--api-key",key,
            "--no-webui","--no-warmup","--reasoning","off","-c","16384","-np","1","-t",Math.Clamp(Environment.ProcessorCount-1,2,8).ToString()})
            start.ArgumentList.Add(a);
        stop.ThrowIfCancellationRequested();
        process=Process.Start(start)??throw new IOException("Cannot start local worker");
        Interlocked.Increment(ref workers);
        process.BeginErrorReadLine(); process.BeginOutputReadLine();
        for(int n=0;n<600;n++)
        {
            if(process.HasExited)throw new IOException($"llama-server exited {process.ExitCode}. Check runtime and available memory.");
            try{using var response=await client.GetAsync("health",stop);if(response.IsSuccessStatusCode)return;}
            catch(HttpRequestException){}
            await Task.Delay(200,stop);
        }
        throw new TimeoutException("Model load timed out");
    }

    public async Task<string> Ask(string system,string evidence,object schema,CancellationToken stop)
    {
        var body=new {messages=new[]{new{role="system",content=system},new{role="user",content=evidence}},
            temperature=0,max_tokens=512,json_schema=schema,chat_template_kwargs=new{enable_thinking=false}};
        using var response=await client.PostAsJsonAsync("v1/chat/completions",body,stop);
        if(!response.IsSuccessStatusCode)throw new IOException($"Local completion returned {response.StatusCode}");
        using var json=JsonDocument.Parse(await response.Content.ReadAsStringAsync(stop));
        process!.Refresh();
        PeakBytes=Math.Max(PeakBytes,process.PeakWorkingSet64);
        return json.RootElement.GetProperty("choices")[0].GetProperty("message").GetProperty("content").GetString()!;
    }

    public async ValueTask DisposeAsync()
    {
        client.Dispose();
        if(process==null)return;
        if(!process.HasExited)process.Kill(true);
        await process.WaitForExitAsync();
        process.Dispose();process=null;
        Interlocked.Decrement(ref workers);
    }
}
