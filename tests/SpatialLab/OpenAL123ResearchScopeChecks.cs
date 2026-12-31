using HapticBridge.Core.Spatial;

// Uses an already explicitly authorized, fresh exact raw scope, but does not
// launch a game/read PCM/create a collector/cache. Every negative tests an
// actual token boundary without altering the scope, game or runtime.
internal static class OpenAL123ResearchScopeChecks
{
    private static void Reject(Action action,string label)
    {
        try{action();}catch(Exception e)when(e is InvalidDataException or IOException or ArgumentException or UnauthorizedAccessException)
        {Console.WriteLine("PASS reject "+label);return;}
        throw new InvalidDataException("Legacy research negative accepted: "+label);
    }
    internal static void Run(string exe,string library,string directory,string hash)
    {
        var game=Game.Manual(Path.GetFullPath(exe));var legacy=OpenAL123ResearchScope.Open(game,Path.GetFullPath(library),Path.GetFullPath(directory),hash);
        var identity=legacy.Runtime;legacy.RequireBeforeLaunch(game,identity,legacy.FeedPath);
        if(identity.Matches(game)||identity.HasPlayableProfile(game,SpatialProfile.Universal))throw new InvalidDataException("Research identity should never qualify production playback");
        Console.WriteLine("PASS exact separate legacy raw scope; not production/runtime playback qualified");
        Reject(()=>legacy.RequireCurrent(game with {Build="tampered"},identity),"changed game build");
        Reject(()=>legacy.RequireCurrent(game,identity with {AdapterFingerprint=new string('0',64)}),"changed runtime identity");
        Reject(()=>legacy.RequireCurrent(game,identity,Path.Combine(directory,"unrelated.jsonl")),"unrelated feed");
        Reject(()=>legacy.RequireCollectorPath(Path.Combine(directory,"collector.json")),"collector outside exact run");
        Reject(()=>legacy.RequireCachePath(Path.Combine(directory,"cache")),"cache outside exact run");
        Reject(()=>OpenAL123ResearchScope.Open(game,Path.GetFullPath(library),Path.GetFullPath(directory),new string('0',64)),"changed grant hash");
        Reject(()=>OpenAL123ResearchScope.Open(game,Path.GetFullPath(exe),Path.GetFullPath(directory),hash),"wrong runtime path/hash");
        Reject(()=>RuntimeSourceIdentity.OpenALQualification(game,Path.GetFullPath(library)),"legacy library cannot be relabeled 1.25.2");
        // Standard constructor must reject before creating any cache.
        Reject(()=>{_ = new Observations(Path.Combine(directory,"unallowed-prod-cache"),game,runtime:identity);},"production observation constructor");
        if(Directory.Exists(Path.Combine(directory,"unallowed-prod-cache")))throw new InvalidDataException("Rejected production observation created cache");
    }
}
