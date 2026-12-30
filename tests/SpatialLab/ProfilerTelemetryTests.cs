using HapticBridge.Core.Spatial;
using System.Net;
using System.Text;
using System.Text.Json;

internal static class ProfilerTelemetryTests
{
    private static void Check(bool ok,string message)
    {if(!ok)throw new Exception("Profiler telemetry: "+message);}

    private sealed class ResponseHandler(string? result) : HttpMessageHandler
    {
        public int Calls;
        public bool Cancelled;
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request,CancellationToken cancellationToken)
        {
            Calls++;
            if(result!=null)
            {
                using var req=JsonDocument.Parse(await request.Content!.ReadAsStringAsync(cancellationToken));
                Check(req.RootElement.GetProperty("max_tokens").GetInt32()==512&&
                    req.RootElement.GetProperty("response_format").GetProperty("type").GetString()=="json_object"&&
                    req.RootElement.GetProperty("temperature").GetInt32()==0,
                    "telemetry altered the existing structured request");
                return new HttpResponseMessage(HttpStatusCode.OK){Content=new StringContent(result,Encoding.UTF8,"application/json")};
            }
            try{await Task.Delay(Timeout.InfiniteTimeSpan,cancellationToken);}
            finally{Cancelled=cancellationToken.IsCancellationRequested;}
            throw new InvalidOperationException("Unexpected uncancelled response wait");
        }
    }
    public static async Task Run()
    {
        static ProfilerWorkerMetrics Parse(string body)
        {
            using var doc=JsonDocument.Parse(body);
            return LocalWorker.ParseMetrics(doc.RootElement,TimeSpan.FromSeconds(2),512);
        }
        var valid=Parse("""{"usage":{"prompt_tokens":250,"completion_tokens":20},"timings":{"prompt_n":50,"cache_n":200,"prompt_ms":120,"predicted_n":20,"predicted_ms":400,"predicted_per_second":50}}""");
        Check(valid is {PromptTokens:250,CompletionTokens:20,CompletionTokensPerSecond:50}&&valid.ResponseTime==TimeSpan.FromSeconds(2)&&valid.PromptProcessingTime==TimeSpan.FromMilliseconds(120)&&valid.GenerationTime==TimeSpan.FromMilliseconds(400),"reported timing or usage lost");
        var cached=Parse("""{"timings":{"prompt_n":8,"cache_n":100,"predicted_n":10,"predicted_per_second":25}}""");
        Check(cached is {PromptTokens:108,CompletionTokens:10,CompletionTokensPerSecond:25},"cached prompt fallback lost or mislabeled");
        var partial=Parse("""{"timings":{"prompt_n":8,"predicted_ms":100,"predicted_n":5}}""");
        Check(partial.PromptTokens==null&&partial.CompletionTokens==5&&partial.CompletionTokensPerSecond==null,"partial metrics invented totals or speed");
        foreach(var malformed in new[]{"{}","{\"usage\":[],\"timings\":null}","{\"usage\":{\"prompt_tokens\":\"ten\",\"completion_tokens\":1.2},\"timings\":{\"predicted_n\":true,\"predicted_per_second\":\"50\"}}",
            "{\"usage\":{\"prompt_tokens\":999999,\"completion_tokens\":-1},\"timings\":{\"prompt_n\":16000,\"cache_n\":999,\"predicted_n\":999999,\"predicted_per_second\":1e100}}"})
        {
            var m=Parse(malformed);
            Check(m.PromptTokens==null&&m.CompletionTokens==null&&m.CompletionTokensPerSecond==null,"malformed/outlandish telemetry was displayed");
        }
        foreach(var odd in new[]{
            """{"timings":{"predicted_n":10,"predicted_per_second":1000000000}}""",
            """{"timings":{"predicted_n":10,"predicted_per_second":2000,"predicted_ms":1000}}""",
            """{"timings":{"predicted_n":10,"predicted_per_second":10,"predicted_ms":0}}"""})
            Check(Parse(odd).CompletionTokensPerSecond==null,"outlandish or contradictory rate accepted");

        Check(Parse("""{"timings":{"prompt_ms":0,"predicted_n":2,"predicted_ms":20}}""") is {PromptProcessingTime:{},GenerationTime:{}}, "cached prompt and generation duration unavailable");
        Check(Parse("""{"timings":{"prompt_ms":-1,"predicted_n":4,"predicted_ms":300001}}""") is {PromptProcessingTime:null,GenerationTime:null},"invalid durations accepted");
        Check(Parse("""{"timings":{"predicted_n":10,"predicted_ms":1000,"predicted_per_second":2000}}""") is {CompletionTokensPerSecond:null,GenerationTime:null},"contradictory generation accepted");

        const string response="""{"choices":[{"message":{"content":"{\"tool\":\"inspect\"}"}}],"usage":{"prompt_tokens":250,"completion_tokens":20},"timings":{"predicted_n":20,"predicted_ms":400,"predicted_per_second":50}}""";
        using(var handler=new ResponseHandler(response))
        using(var client=new HttpClient(handler){BaseAddress=new Uri("http://127.0.0.1:24567/")})
        {
            ProfilerWorkerMetrics? telemetry=null;
            string answer=await LocalWorker.AskCompletion(client,"fixed system","fixed evidence",new{type="object"},default,m=>telemetry=m);
            Check(answer=="{\"tool\":\"inspect\"}"&&telemetry is {CompletionTokens:20,CompletionTokensPerSecond:50}&&handler.Calls==1,
                "nonstream response telemetry changed content or request count");
            answer=await LocalWorker.AskCompletion(client,"fixed system","fixed evidence",new{type="object"},default,_=>throw new Exception("observer unavailable"));
            Check(answer=="{\"tool\":\"inspect\"}","optional observer failure affected response");
        }
        using(var handler=new ResponseHandler(null))
        using(var client=new HttpClient(handler){BaseAddress=new Uri("http://127.0.0.1:24567/")})
        using(var cancellation=new CancellationTokenSource())
        {
            int reported=0;
            cancellation.CancelAfter(80);
            try
            {
                await LocalWorker.AskCompletion(client,"fixed system","fixed evidence",new{type="object"},cancellation.Token,_=>reported++);
                throw new Exception("Cancelled response unexpectedly completed");
            }
            catch(OperationCanceledException){}
            Check(reported==0&&handler.Cancelled,"cancelled response created telemetry");
        }
        Console.WriteLine("PASS pinned nonstream timing/usage telemetry, malformed values, cancellation and no response mutation");
    }
}
