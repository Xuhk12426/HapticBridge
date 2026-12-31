using System.Text.Json;

namespace HapticBridge.Core.Spatial;

// Explicit offline research seam. Host constructs these immutable snapshots
// from the exact currently admitted sources, never model-provided file paths.
// The ordinary production worker contract and schema remain unchanged.
public enum ProfilerResearchPhase { Plan, Classify, Review, Other }
public sealed record ProfilerResearchInstance(Guid CaptureId,Guid SessionId,long Instance,long Generation,string? HistorySha256=null);
public sealed record ProfilerResearchSource(string Selector,string Id,string Provenance,
    string EvidenceDigest,bool CertainAllowed,bool SampleFactRequired,
    IReadOnlyList<ProfilerResearchInstance> RetainedInstances,JsonElement Evidence,JsonElement? Detail=null);
public sealed record ProfilerResearchTurn(ProfilerResearchPhase Phase,string GameId,string Build,string AdapterFingerprint,
    IReadOnlyList<ProfilerResearchSource> Sources,string System,string Evidence,JsonElement Schema,string? RequestedReference=null);
public sealed record ProfilerResearchCommit(string GameId,string Build,string AdapterFingerprint,IReadOnlyList<ProfilerResearchSource> Sources);

public interface IProfilerResearchWorker:IProfilerWorker
{
    Task<string> AskResearch(ProfilerResearchTurn turn,CancellationToken stop);
    void ValidateResearchCommit(ProfilerResearchCommit commit,CancellationToken stop);
}

// The marked research root must select its worker before opening any
// profile state. Transfer the worker exactly once to the normal lifetime.
internal sealed class ProfilerEarlyResearchLease(IProfilerWorker? worker):IAsyncDisposable
{
    private IProfilerWorker? held=worker;
    public IProfilerWorker? Worker=>held;
    public IProfilerWorker? Take()=>Interlocked.Exchange(ref held,null);
    public async ValueTask DisposeAsync(){if(Take() is {} current)await current.DisposeAsync();}
}
