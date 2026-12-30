using HapticBridge.Core.Spatial;

internal static class PlayGateMaintenanceTests
{
    private static void Check(bool value,string message)
    {if(!value)throw new InvalidOperationException("Maintenance gate: "+message);}
    private static void Reject<T>(Action action,string message) where T:Exception
    {try{action();}catch(T){return;}throw new InvalidOperationException("Maintenance gate accepted: "+message);}
    public static async Task Run()
    {
        using(var gate=new PlayGate())
        {
            Reject<InvalidOperationException>(()=>gate.BeginMaintenance(),"unknown game state");
            gate.Observe(false);
            // Explicit install lease blocks companion/app launch and AI but
            // never reports adaptive profiling in progress.
            using var first=gate.BeginMaintenance();
            Check(gate.Maintenance&&gate.Busy&&!gate.Profiling,"distinct exclusive maintenance status");
            Reject<MaintenanceInProgressException>(()=>gate.BeginMaintenance(),"concurrent installer");
            Reject<MaintenanceInProgressException>(()=>gate.RequireLaunchReady(),"launch while editing game files");
            Reject<MaintenanceInProgressException>(()=>gate.Profile(_=>Task.CompletedTask),"AI profile during installer");
            gate.Cancel();
            Check(gate.Maintenance,"cancel AI does not force-release directory mutation");
            first.Dispose();
            Check(!gate.Maintenance&&!gate.Busy&&!gate.Profiling,"release restores idle");
            using var second=gate.BeginMaintenance();
            first.Dispose(); // stale lease cannot release the new transaction
            Check(gate.Maintenance,"idempotent release and successor ownership");
            second.Dispose();
            await gate.RequireLaunchReady();
            Reject<InvalidOperationException>(()=>gate.BeginMaintenance(),"launch reserved first");
        }
        using(var gate=new PlayGate())
        {
            gate.Observe(false);
            var entered=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var finish=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            var profiling=gate.Profile(async _=>{entered.SetResult();await finish.Task;});
            await entered.Task.WaitAsync(TimeSpan.FromSeconds(3));
            Reject<InvalidOperationException>(()=>gate.BeginMaintenance(),"active profiling");
            finish.SetResult();await profiling.WaitAsync(TimeSpan.FromSeconds(3));
            using var lease=gate.BeginMaintenance();
            Check(!gate.Profiling,"maintenance starts only after finished AI job");
        }
        using(var gate=new PlayGate())
        {
            gate.Observe(false);
            using var lease=gate.BeginMaintenance();
            var external=gate.ObserveAndQuiesce();
            Check(!external.IsCompleted&&gate.Busy&&gate.Maintenance&&!gate.Profiling,"external game wait remains pending, not falsely AI");
            Reject<MaintenanceInProgressException>(()=>gate.RequireLaunchReady(),"launch while external observer waits");
            var barrier=gate.Barrier();
            Check(!barrier.IsCompleted,"shutdown waits safely for transaction completion");
            lease.Dispose();
            await Task.WhenAll(external,barrier).WaitAsync(TimeSpan.FromSeconds(3));
            Check(gate.Busy&&!gate.Maintenance&&!gate.Profiling,"external/closing reservation preserved");
        }
        using(var gate=new PlayGate())
        {
            gate.Observe(false);
            using var lease=gate.BeginMaintenance();
            gate.Dispose();
            Check(gate.Maintenance,"close mark alone does not force-unlock ongoing mutation");
            Reject<ObjectDisposedException>(()=>gate.BeginMaintenance(),"closed gate");
            Reject<ObjectDisposedException>(()=>gate.RequireLaunchReady(),"launch after shutdown");
            lease.Dispose();
            Check(!gate.Maintenance,"transaction safely released after close");
        }
        Console.WriteLine("PASS game adapter maintenance lease: launch/AI exclusion, truthful status, idempotent release, external-game and shutdown quiescence");
    }
}
