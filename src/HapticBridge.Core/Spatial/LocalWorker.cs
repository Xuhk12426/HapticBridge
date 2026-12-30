using System.Diagnostics;
using System.Net;
using System.Net.Http.Json;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text;
using System.Runtime.InteropServices;

namespace HapticBridge.Core.Spatial;

// Server-reported timing/usage only; there is deliberately no prompt or
// generated text in this optional diagnostics contract.
public sealed record ProfilerWorkerMetrics(long? PromptTokens,long? CompletionTokens,double? CompletionTokensPerSecond,TimeSpan ResponseTime,TimeSpan? PromptProcessingTime=null,TimeSpan? GenerationTime=null);
public interface IProfilerWorker : IAsyncDisposable
{
    long PeakBytes { get; }
    ProfilerWorkerMetrics? LastMetrics => null;
    Task Start(string directory, CancellationToken stop);
    Task<string> Ask(string system, string evidence, object schema, CancellationToken stop);
}

public sealed class LocalWorker : IProfilerWorker
{
    public const string Model = "Qwen3.5-4B-Q4_K_M.gguf";
    public const string Digest = "00FE7986FF5F6B463E62455821146049DB6F9313603938A70800D1FB69EF11A4";
    private readonly HttpClient client = new(new HttpClientHandler { UseProxy = false, AllowAutoRedirect = false })
    { Timeout = TimeSpan.FromMinutes(5), MaxResponseContentBufferSize = 65536 };
    private Process? process;
    private FileStream? packageLease;
    private Microsoft.Win32.SafeHandles.SafeFileHandle? job;
    private static int workers;
    public static bool Alive => Volatile.Read(ref workers) > 0;
    public long PeakBytes { get; private set; }
    public ProfilerWorkerMetrics? LastMetrics { get; private set; }
    // Canonical manifests independently derived from the two pinned
    // b13368 official Windows archive SHA-256s. A modified executable and
    // its modified adjacent engine.json cannot authorize each other.
    private static readonly string[] EnginePins=[
        "A5A00740C3B11A6563C4BEA913D6A6E6DDD840A41D59D6394C8CA7C6CE3709B8",
        "3019F6449103D4D879008897EC7969F8E728B26166FAB5479ED05733EA7E9BE6"];
    public static string CanonicalEngineDigest(IReadOnlyDictionary<string,string> hashes)
    {
        if(hashes.Count is <1 or >256 || !hashes.ContainsKey("llama-server.exe") ||
            hashes.Keys.Distinct(StringComparer.OrdinalIgnoreCase).Count()!=hashes.Count ||
            hashes.Any(pair=>!System.Text.RegularExpressions.Regex.IsMatch(pair.Key,@"\A[A-Za-z0-9_.-]{1,128}\z") ||
                !(pair.Key=="llama-server.exe" || pair.Key.EndsWith(".dll",StringComparison.OrdinalIgnoreCase)) ||
                pair.Value==null || !System.Text.RegularExpressions.Regex.IsMatch(pair.Value,@"\A[0-9A-F]{64}\z")))
            throw new IOException("Invalid engine manifest.");
        var canonical=new StringBuilder();
        foreach(var pair in hashes.OrderBy(p=>p.Key,StringComparer.Ordinal))
            canonical.Append(pair.Key).Append('\0').Append(pair.Value).Append('\n');
        return Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(canonical.ToString())));
    }
    public static Task VerifyEngine(string directory,CancellationToken stop)=>VerifyEngineAgainst(directory,EnginePins,stop);
    // The deterministic fixture uses its own pinned inert manifest, while the
    // actual Start path always calls VerifyEngine with official pins.
    public static Task VerifyEngineAgainst(string directory,IReadOnlyCollection<string> expectedDigests,CancellationToken stop)
        =>VerifyEngineDigestAgainst(directory,expectedDigests,stop);
    private static async Task<string> VerifyEngineDigestAgainst(string directory,IReadOnlyCollection<string> expectedDigests,CancellationToken stop)
    {
        var root = Files.PlainDirectory(directory);
        var hashes = Files.Load<Dictionary<string, string>>(Path.Combine(root, "engine.json"))
            ?? throw new IOException("Missing engine manifest");
        string manifestDigest=CanonicalEngineDigest(hashes);
        if(!expectedDigests.Contains(manifestDigest,StringComparer.Ordinal))
            throw new IOException("Engine manifest differs from the pinned runtime. Reinstall.");
        foreach (var file in Directory.EnumerateFiles(root))
        {
            stop.ThrowIfCancellationRequested();
            string name = Path.GetFileName(file);
            if (!name.EndsWith(".dll", StringComparison.OrdinalIgnoreCase) &&
                !name.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)) continue;
            if (new FileInfo(file).LinkTarget != null || !hashes.Remove(name, out var hash))
                throw new IOException("Unexpected engine file. Reinstall.");
            await using var stream = Files.OpenScopedRead(root,file);
            if (hash != Convert.ToHexString(await SHA256.HashDataAsync(stream, stop)))
                throw new IOException("Engine integrity check failed. Reinstall.");
        }
        if (hashes.Count != 0) throw new IOException("Missing engine file. Reinstall.");
        return manifestDigest;
    }

    // Shared with the installer. Keep the lease outside the replaceable
    // package directory and hold through verified process termination.
    public static FileStream AcquirePackageLease(string directory)
    {
        var parent=Files.PlainDirectory(Path.GetDirectoryName(Path.GetFullPath(directory))!);
        try { return Files.ExclusiveLease(parent,".profiler.lock"); }
        catch(IOException error){throw new IOException("Profiler package is in use or being changed. Wait for it to finish.",error);}
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct MemoryStatus
    {
        public uint Length, MemoryLoad;
        public ulong TotalPhysical, AvailablePhysical, TotalPageFile, AvailablePageFile,
            TotalVirtual, AvailableVirtual, AvailableExtendedVirtual;
    }
    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GlobalMemoryStatusEx(ref MemoryStatus status);

    private static (ulong Total, ulong Available) PhysicalMemory()
    {
        var status = new MemoryStatus { Length = (uint)Marshal.SizeOf<MemoryStatus>() };
        if (!GlobalMemoryStatusEx(ref status)) throw new IOException("Unable to verify available Windows physical memory.");
        return (status.TotalPhysical, status.AvailablePhysical);
    }

    // A CPU runtime is explicitly CPU-only even when llama.cpp's pinned
    // release defaults to auto-detecting devices. Optional Vulkan uses the
    // runtime's own memory-fit policy; this is a request, not a GPU guarantee.
    internal static string[] StartupArguments(string modelPath,int port,int processors,bool vulkan)
    {
        int threads=Math.Clamp(processors-1,1,8);
        List<string> args=["-m",modelPath,"--host","127.0.0.1","--port",port.ToString(System.Globalization.CultureInfo.InvariantCulture),"--log-disable",
            "--no-webui","--no-warmup","--reasoning","off","-c","16384","-np","1","-t",threads.ToString(System.Globalization.CultureInfo.InvariantCulture)];
        if(vulkan)args.AddRange(["--gpu-layers","auto","--fit","on"]);
        else args.AddRange(["--device","none","--gpu-layers","0"]);
        return [..args];
    }

    internal static readonly TimeSpan StartupTimeout=TimeSpan.FromMinutes(2);
    // A hung health request must not use the five-minute completion timeout
    // or outlive the startup deadline. No disposal/termination happens in
    // this probe; the caller retains the package lease through verified exit.
    internal static async Task WaitUntilHealthy(HttpClient client,Func<int?> exitCode,TimeSpan timeout,CancellationToken stop)
    {
        using var startup=CancellationTokenSource.CreateLinkedTokenSource(stop);
        startup.CancelAfter(timeout);
        try
        {
            while(true)
            {
                startup.Token.ThrowIfCancellationRequested();
                if(exitCode() is int code)throw new IOException($"llama-server exited {code}. Check runtime and available memory.");
                try
                {
                    using var response=await client.GetAsync("health",startup.Token);
                    startup.Token.ThrowIfCancellationRequested();
                    if(response.IsSuccessStatusCode)return;
                }
                catch(HttpRequestException){}
                await Task.Delay(200,startup.Token);
            }
        }
        catch(OperationCanceledException) when(!stop.IsCancellationRequested)
        {throw new TimeoutException("Model load timed out");}
    }

    public async Task Start(string directory, CancellationToken stop)
    {
        if (!OperatingSystem.IsWindows() || !Environment.Is64BitProcess)
            throw new PlatformNotSupportedException("Real profiling is restricted to local 64-bit Windows. Run SpatialLab without arguments for deterministic fixtures.");
        if (!Directory.Exists(directory)) throw new IOException("Install the optional profiler with tools/Install-SpatialProfiler.ps1.");
        var root = Files.PlainDirectory(directory);
        if(packageLease!=null)throw new InvalidOperationException("Worker already started.");
        packageLease=AcquirePackageLease(root);
        string path = Path.Combine(root, Model);
        string exe = Path.Combine(root, "llama-server.exe");
        if (new FileInfo(path) is not { Length: 2740937888, LinkTarget: null } || !File.Exists(exe))
            throw new IOException("Install the optional profiler with tools/Install-SpatialProfiler.ps1.");
        var memory = PhysicalMemory();
        // Provisional preflight, not a benchmarked minimum or GPU allocation guarantee.
        if (memory.Total < 8_000_000_000 ||
           memory.Available < 5_000_000_000 ||
           new DriveInfo(Path.GetPathRoot(root)!).AvailableFreeSpace < 128_000_000)
            throw new IOException($"Current profiling preflight requires 8 GB physical memory, 5 GB available and 128 MB free storage (provisional, not a qualified minimum). Available memory: {memory.Available/1_000_000_000.0:F1} GB. Close other applications or free storage, then retry.");
        await using (var input = Files.OpenScopedRead(root,path))
            if (Convert.ToHexString(await SHA256.HashDataAsync(input, stop)) != Digest) throw new InvalidDataException("Model hash mismatch");
        string verifiedEngine=await VerifyEngineDigestAgainst(root,EnginePins,stop);
        bool vulkan=verifiedEngine==EnginePins[1];
        int port;
        using (var listener = new TcpListener(IPAddress.Loopback, 0)) { listener.Start(); port = ((IPEndPoint)listener.LocalEndpoint).Port; }
        string key = Convert.ToHexString(RandomNumberGenerator.GetBytes(32));
        client.BaseAddress = new Uri($"http://127.0.0.1:{port}/");
        client.DefaultRequestHeaders.Authorization = new("Bearer", key);
        async Task Launch(bool accelerate)
        {
            var start = new ProcessStartInfo(exe)
            {
                WorkingDirectory = root,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardError = true,
                RedirectStandardOutput = true
            };
            foreach (var variable in start.Environment.Keys.ToArray())
                if (variable.StartsWith("LLAMA_", StringComparison.OrdinalIgnoreCase) || variable.StartsWith("GGML_", StringComparison.OrdinalIgnoreCase))
                    start.Environment.Remove(variable);
            start.Environment["LLAMA_API_KEY"] = key;
            foreach(var a in StartupArguments(path,port,Environment.ProcessorCount,accelerate))start.ArgumentList.Add(a);
            stop.ThrowIfCancellationRequested();
            process = Process.Start(start) ?? throw new IOException("Cannot start local worker");
            Interlocked.Increment(ref workers);
            job = WorkerLifetime.Attach(process);
            process.BeginErrorReadLine(); process.BeginOutputReadLine();
            await WaitUntilHealthy(client,()=>process.HasExited?process.ExitCode:null,StartupTimeout,stop);
        }
        try { await Launch(vulkan); }
        catch(Exception error) when(vulkan&&!stop.IsCancellationRequested&&
            (error is IOException or TimeoutException or System.ComponentModel.Win32Exception))
        {
            // Optional Vulkan may fail before the CPU backend is even
            // available (e.g. loader/driver mismatch). Do not assert that
            // changing flags in that package is a qualified fallback or
            // start a second worker while termination remains unverified.
            // The usual await-using disposal retains the lease until exit.
            throw new IOException("Optional Vulkan runtime could not start. Install the CPU runtime; verified model weights are reused. Check available memory and runtime requirements.",error);
        }
    }

    public async Task<string> Ask(string system, string evidence, object schema, CancellationToken stop)
    {
        LastMetrics=null;
        string answer=await AskCompletion(client,system,evidence,schema,stop,m=>LastMetrics=m);
        // Metrics collection is optional; an exited or inaccessible process
        // cannot turn an otherwise valid model response into a failed parse.
        try
        {
            process!.Refresh();
            PeakBytes = Math.Max(PeakBytes, process.PeakWorkingSet64);
        }
        catch(Exception error) when(error is InvalidOperationException or System.ComponentModel.Win32Exception){}
        return answer;
    }
    // A typed multi-source batch can require more than the old 512-token
    // completion cap even though the JSON is comfortably inside the
    // externally validated 4096-character result bound. Single decisions
    // retain the smaller budget; larger batches get a proportional bounded
    // allowance. No extra free-form response channel is introduced.
    internal static int CompletionTokenBudget(object schema)
    {
        int MaxBatch(JsonElement element)
        {
            if(element.ValueKind==JsonValueKind.Object)
            {
                int own=element.TryGetProperty("maxItems",out var count)&&count.TryGetInt32(out int n)?Math.Clamp(n,1,4):1;
                foreach(var property in element.EnumerateObject())own=Math.Max(own,MaxBatch(property.Value));
                return own;
            }
            if(element.ValueKind==JsonValueKind.Array)return element.EnumerateArray().Select(MaxBatch).DefaultIfEmpty(1).Max();
            return 1;
        }
        return Math.Clamp(MaxBatch(JsonSerializer.SerializeToElement(schema))*256,512,1024);
    }

    // The Linux qualification worker in SpatialLab uses the identical request
    // schema and response parser; production process startup remains Windows-pinned.
    internal static Task<string> AskCompletion(HttpClient client,string system,string evidence,object schema,CancellationToken stop)
        =>AskCompletion(client,system,evidence,schema,stop,null);
    // The pinned b13368 chat API includes optional usage and timings fields.
    // prompt_n counts uncached prompt evaluation; total prompt count uses
    // usage.prompt_tokens or prompt_n+cache_n, never prompt_n alone.
    // Accept only plausible bounded fields; unavailable telemetry must not
    // modify model answers, acceptance, or the original request schema.
    internal static ProfilerWorkerMetrics ParseMetrics(JsonElement response,TimeSpan responseTime,int completionBudget)
    {
        static long? Count(JsonElement obj,string name,int max)
            =>obj.ValueKind==JsonValueKind.Object&&obj.TryGetProperty(name,out var e)&&e.ValueKind==JsonValueKind.Number&&e.TryGetInt64(out long n)&&n>=0&&n<=max?n:null;
        static double? Rate(JsonElement obj,string name)
            =>obj.ValueKind==JsonValueKind.Object&&obj.TryGetProperty(name,out var e)&&e.ValueKind==JsonValueKind.Number&&e.TryGetDouble(out double n)&&double.IsFinite(n)&&n>0&&n<=1_000_000?n:null;
        static TimeSpan? Duration(JsonElement obj,string name,bool allowZero)
            =>obj.ValueKind==JsonValueKind.Object&&obj.TryGetProperty(name,out var e)&&e.ValueKind==JsonValueKind.Number&&e.TryGetDouble(out double ms)&&double.IsFinite(ms)&&ms<=300_000&&(allowZero?ms>=0:ms>0)?TimeSpan.FromMilliseconds(ms):null;
        JsonElement usage=default,timings=default;
        if(response.ValueKind==JsonValueKind.Object)
        {response.TryGetProperty("usage",out usage);response.TryGetProperty("timings",out timings);}
        const int contextTokens=16384;
        long? prompt=Count(usage,"prompt_tokens",contextTokens);
        if(prompt==null&&Count(timings,"prompt_n",contextTokens) is long fresh&&Count(timings,"cache_n",contextTokens) is long cached&&fresh+cached<=contextTokens)
            prompt=fresh+cached;
        long? predicted=Count(timings,"predicted_n",completionBudget);
        long? completion=Count(usage,"completion_tokens",completionBudget)??predicted;
        // Speed is the actual server-reported generation rate, not tokens
        // divided by wall-clock completion (which includes prompt/loading).
        double? rate=predicted>0?Rate(timings,"predicted_per_second"):null;
        // If the runtime supplies its own elapsed generation milliseconds,
        // reject contradictory timing fields instead of reporting nonsense.
        // The measured rate itself is never reconstructed from wall time.
        TimeSpan? promptTime=Duration(timings,"prompt_ms",true);
        TimeSpan? generationTime=predicted>0?Duration(timings,"predicted_ms",false):null;
        if(rate is double reported&&timings.TryGetProperty("predicted_ms",out _)&&
            (generationTime is not TimeSpan length||Math.Abs(reported-predicted!.Value/length.TotalSeconds)>Math.Max(1,reported*.1)))
        {rate=null;generationTime=null;}
        return new(prompt,completion,rate,responseTime,promptTime,generationTime);
    }

    internal static async Task<string> AskCompletion(HttpClient client,string system,string evidence,object schema,CancellationToken stop,Action<ProfilerWorkerMetrics>? telemetry)
    {
        if(client.BaseAddress is not {Scheme:"http"} uri||!IPAddress.TryParse(uri.Host,out var address)||!IPAddress.IsLoopback(address))
            throw new IOException("Profiler requires a local loopback worker.");
        int completionBudget=CompletionTokenBudget(schema);
        var responseClock=Stopwatch.StartNew();
        var body = new
        {
            messages = new[] { new { role = "system", content = system }, new { role = "user", content = evidence } },
            temperature = 0,
            max_tokens = completionBudget,
            response_format = new { type = "json_object", schema },
            chat_template_kwargs = new { enable_thinking = false }
        };
        using var response = await client.PostAsJsonAsync("v1/chat/completions", body, stop);
        if (!response.IsSuccessStatusCode) throw new IOException($"Local completion returned {response.StatusCode}");
        using var json = JsonDocument.Parse(await response.Content.ReadAsStringAsync(stop));
        string answer=json.RootElement.GetProperty("choices")[0].GetProperty("message").GetProperty("content").GetString()!;
        stop.ThrowIfCancellationRequested();
        if(telemetry!=null)
        {
            try{telemetry(ParseMetrics(json.RootElement,responseClock.Elapsed,completionBudget));}
            catch(Exception){} // diagnostics cannot modify response acceptance
        }
        return answer;
    }

    public async ValueTask DisposeAsync()
    {
        client.Dispose();
        var running = Interlocked.Exchange(ref process, null);
        if (running == null) { Interlocked.Exchange(ref packageLease,null)?.Dispose(); return; }
        var lease=Interlocked.Exchange(ref packageLease,null);
        job?.Dispose(); job = null;
        try
        {
            try { if (!running.HasExited) running.Kill(true); }
            catch (InvalidOperationException) when (running.HasExited) { }
            await running.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(10));
        }
        catch (Exception error) when (error is TimeoutException or InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            // Do not block the UI forever or falsely mark an unverified process
            // as down. The controlled play barrier observes Alive until the
            // native process has actually exited.
            if (!running.HasExited)
            {
                _ = Task.Run(async () =>
                {
                    try { await running.WaitForExitAsync(); }
                    catch (Exception) { return; } // stay fail-closed if exit cannot be verified
                    running.Dispose();
                    lease?.Dispose();
                    Interlocked.Decrement(ref workers);
                });
                throw new IOException("Profiling worker shutdown could not be verified. Controlled launch remains blocked until it exits.", error);
            }
        }
        running.Dispose();
        lease?.Dispose();
        Interlocked.Decrement(ref workers);
    }
}
