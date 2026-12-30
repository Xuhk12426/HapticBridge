// Private source-level native qualification route only. The flag alone does
// not enable any package: the separate candidate hash catalog must also match.
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
using HapticBridge.Core.Spatial;
namespace HapticBridge.UI.Views;
public partial class MainWindow
{
    private readonly RuntimeNextLaunchCoordinator nextLaunch=new(SpatialRoot);
    private Game? nextLaunchGame;
    private RuntimeNextLaunchSession? nextLaunchSession;
    private bool armingRuntimeHandoff;

    private RuntimeNextLaunchIntent? NextLaunchIntent(Game game)
    {
        var pref=Pref(game);
        if(!pref.Enabled||!pref.AutoExporter||!UsesEngineRoute(pref)||pref.Adapter!=EventAdapter.Generic||
            !UnityObserverPackageCatalog.ApprovedNextLaunchInstalled(game))return null;
        var id=RuntimeSourceIdentity.TryDeclaredUnity(game,AuthorizedGameDescriptor.Read(game),allowNextLaunchCandidate:true);
        if(id==null)return null;
        var profile=RouteProfiles.Load(SpatialRoot,game,ProfileRoute.Engine,runtimeFingerprint:id.AdapterFingerprint);
        var policy=pref.UsePartialEngineOnly&&id.HasPlayableProfile(game,profile)?
            EngineFeedPolicy.PartialIsolated:EngineFeedPolicy.ObserveOnly;
        return new(game,id,policy,profile);
    }
    private async Task ToggleRuntimeHandoff(Game game)
    {
        if(nextLaunch.Status!=RuntimeNextLaunchStatus.Idle){await CancelRuntimeHandoff();return;}
        if(armingRuntimeHandoff||activeGameCount!=0||!libraryReady||libraryRefreshing||playGate.Busy||
            playGate.Maintenance||playGate.Profiling||WirelessPanel.RemoteActive)
            throw new InvalidOperationException("Close games and other jobs before arming a runtime handoff.");
        if(!await NoticeWindow.Confirm(this,"Experimental next-launch handoff",
            "Authorize this exact installed offline game for a single launch in the next 30 seconds. Native Windows compatibility is not yet qualified.",
            "Arm next launch"))return;
        armingRuntimeHandoff=true;
        try
        {
            await playGate.RequireLaunchReady();
            var watch=new ProcessWatch();
            var copy=library.ToArray();
            var running=await Task.Run(()=>watch.Scan(copy));
            if(playGate.Busy||playGate.Maintenance||playGate.Profiling||WirelessPanel.RemoteActive)
                throw new InvalidOperationException("Another job has started.");
            var intent=NextLaunchIntent(game)??throw new InvalidOperationException("Exact private candidate package and engine selection required.");
            await nextLaunch.ArmAsync(intent,new(running,watch.SelectedPid,watch.ActiveGameCount,watch.AmbiguousSession));
            nextLaunchGame=game;
            libraryStatus="Experimental handoff armed for 30 seconds. Launch the exact registered executable.";
        }
        finally{armingRuntimeHandoff=false;}
    }
    private async Task<bool> ReconcileRuntimeHandoff(RuntimeNextLaunchWatch watch)
    {
        if(armingRuntimeHandoff)return false;
        var prior=nextLaunchSession;
        RuntimeNextLaunchIntent? intent=null;
        try
        {
            if(nextLaunchGame is {} game&&!playGate.Maintenance&&!playGate.Profiling&&!WirelessPanel.RemoteActive)
                intent=NextLaunchIntent(game);
            nextLaunchSession=await nextLaunch.ReconcileAsync(watch,intent);
            if(nextLaunch.Status==RuntimeNextLaunchStatus.Idle)nextLaunchGame=null;
            return prior!=nextLaunchSession;
        }
        catch
        {
            await CancelRuntimeHandoff();throw;
        }
    }
    private RuntimeNextLaunchSession? MatchedRuntimeHandoff(Game game)
        =>nextLaunchSession is {} session&&session.Game==game&&detectedPid==session.Process.Pid&&activeGameCount==1&&
            NextLaunchIntent(game) is {} intent&&nextLaunch.MatchesBoundIntent(session,intent)?session:null;
    private async Task CancelRuntimeHandoff()
    {nextLaunchGame=null;nextLaunchSession=null;await nextLaunch.CancelAsync();}
}
#endif
