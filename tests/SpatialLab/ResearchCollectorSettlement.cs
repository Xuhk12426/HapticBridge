using System.Diagnostics;

// Same watcher used by the exact research collector and model-free regression
// fixtures. Delegates do not confer authority: the production call binds them
// exclusively to the already validated, one-use private host grant.
internal static class ResearchCollectorSettlement
{
    internal static async Task<int> Await(DateTimeOffset deadline,CancellationTokenSource stop,
        Action requireLiveGrant,Func<int?> settledNormalExitCount,Func<int> receivedCount)
    {
        var remaining=deadline-DateTimeOffset.UtcNow;
        var elapsed=Stopwatch.StartNew();
        void RequireTime()
        {
            if(stop.IsCancellationRequested||remaining<=elapsed.Elapsed||DateTimeOffset.UtcNow>=deadline)
                throw new InvalidDataException("Legacy normal-exit settlement exceeded trusted deadline");
        }
        void RequireLiveTime(){RequireTime();requireLiveGrant();RequireTime();}
        try
        {
            while(true)
            {
                RequireLiveTime();
                if(settledNormalExitCount() is {} count)
                {
                    RequireLiveTime();
                    if(count<=0)throw new InvalidDataException("Legacy normal-exit settlement count missing");
                    while(receivedCount()<count)
                    {
                        await Task.Delay(100,stop.Token);RequireLiveTime();
                    }
                    // Preserve the existing 5ms clock's bounded dispatch drain.
                    await Task.Delay(500,stop.Token);
                    RequireLiveTime();
                    if(receivedCount()!=count)throw new InvalidDataException("Legacy settled normal-exit feed count mismatch");
                    return count;
                }
                await Task.Delay(500,stop.Token);
            }
        }
        catch(OperationCanceledException)when(stop.IsCancellationRequested)
        {throw new InvalidDataException("Legacy normal-exit settlement exceeded trusted deadline");}
        finally{stop.Cancel();}
    }
}
