using HapticBridge.Core.Spatial;
using System.Diagnostics;
using System.Net;

internal static class LocalWorkerStartupTests
{
    private static void Require(bool condition,string message)
    { if(!condition)throw new Exception("Local worker startup: "+message); }

    private sealed class Handler(bool healthy) : HttpMessageHandler
    {
        public int Calls;
        public bool Cancelled;
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request,CancellationToken cancellationToken)
        {
            Calls++;
            if(healthy)return new HttpResponseMessage(HttpStatusCode.OK);
            try{await Task.Delay(Timeout.InfiniteTimeSpan,cancellationToken);}
            finally{Cancelled=cancellationToken.IsCancellationRequested;}
            throw new InvalidOperationException("Unexpected uncancelled health wait");
        }
    }

    public static async Task Run()
    {
        static string Value(string[] args,string name)
        {
            int i=Array.IndexOf(args,name);
            return i>=0&&i<args.Length-1?args[i+1]:"";
        }
        var cpu=LocalWorker.StartupArguments("model.gguf",24567,1,false);
        Require(Value(cpu,"--device")=="none"&&Value(cpu,"--gpu-layers")=="0"&&Value(cpu,"-t")=="1",
            "CPU backend or one-core thread budget is implicit/incorrect");
        var dual=LocalWorker.StartupArguments("model.gguf",24567,2,false);
        Require(Value(dual,"-t")=="1","two-core host does not reserve a logical thread");
        var vulkan=LocalWorker.StartupArguments("model.gguf",24567,24,true);
        Require(Value(vulkan,"--gpu-layers")=="auto"&&Value(vulkan,"--fit")=="on"&&
            Value(vulkan,"--device")==""&&Value(vulkan,"-t")=="8","optional acceleration does not use bounded runtime policy");
        foreach(var args in new[]{cpu,dual,vulkan})
            Require(Value(args,"-c")=="16384"&&Value(args,"-np")=="1"&&Value(args,"--host")=="127.0.0.1",
                "startup policy changed the existing context, parallelism or loopback binding");
        Require(LocalWorker.StartupTimeout==TimeSpan.FromMinutes(2),"startup timeout drifted");
        using(var handler=new Handler(false))
        using(var client=new HttpClient(handler){BaseAddress=new Uri("http://127.0.0.1:24567/"),Timeout=TimeSpan.FromMinutes(5)})
        {
            var timer=Stopwatch.StartNew();
            try
            {
                await LocalWorker.WaitUntilHealthy(client,()=>null,TimeSpan.FromMilliseconds(80),default);
                throw new Exception("Hung health probe unexpectedly succeeded");
            }
            catch(TimeoutException){}
            Require(handler.Calls==1&&handler.Cancelled&&timer.Elapsed<TimeSpan.FromSeconds(3),"hung health request ignored the startup deadline");
        }
        using(var handler=new Handler(false))
        using(var client=new HttpClient(handler){BaseAddress=new Uri("http://127.0.0.1:24567/")})
        using(var cancellation=new CancellationTokenSource())
        {
            cancellation.CancelAfter(80);
            try
            {
                await LocalWorker.WaitUntilHealthy(client,()=>null,TimeSpan.FromSeconds(3),cancellation.Token);
                throw new Exception("Cancelled health probe unexpectedly succeeded");
            }
            catch(OperationCanceledException){}
            Require(cancellation.IsCancellationRequested&&handler.Cancelled,"caller cancellation converted to timeout or not propagated");
        }
        using(var handler=new Handler(true))
        using(var client=new HttpClient(handler){BaseAddress=new Uri("http://127.0.0.1:24567/")})
        {
            try
            {
                await LocalWorker.WaitUntilHealthy(client,()=>17,TimeSpan.FromSeconds(3),default);
                throw new Exception("Exited worker unexpectedly healthy");
            }
            catch(IOException){}
            Require(handler.Calls==0,"health probe ignored actual worker exit");
            await LocalWorker.WaitUntilHealthy(client,()=>null,TimeSpan.FromSeconds(3),default);
            Require(handler.Calls==1,"healthy startup required unnecessary requests");
        }
        Console.WriteLine("PASS CPU-first worker flags, bounded startup and caller cancellation (no model/Windows execution)");
    }
}
