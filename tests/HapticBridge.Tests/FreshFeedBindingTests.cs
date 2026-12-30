using HapticBridge.Core.Spatial;
using HapticBridge.UI.Views;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class FreshFeedBindingTests
{
    [TestMethod]
    public void OnlySameLiveFreshSessionCanSurviveOutputRestart()
    {
        var binding=new MainWindow.FreshFeedBinding("local-game","build","new-log",EventAdapter.Generic,
            new string('A',64),1234,EngineFeedPolicy.PartialIsolated);
        Assert.IsTrue(binding.Matches(binding with {},true));
        Assert.IsFalse(binding.Matches(binding,false));
        foreach(var changed in new[]{
            binding with {GameId="other"}, binding with {Build="changed"}, binding with {Path="stale-log"},
            binding with {Adapter=EventAdapter.OpenAL}, binding with {RuntimeFingerprint=new string('B',64)},
            binding with {RuntimeFingerprint=null}, binding with {Pid=2345}, binding with {Pid=null},
            binding with {Policy=EngineFeedPolicy.ObserveOnly}, binding with {Policy=EngineFeedPolicy.CompleteExporter}})
            Assert.IsFalse(binding.Matches(changed,true),"No reuse after changing "+changed);
        var unbound=binding with {Pid=null};
        Assert.IsFalse(unbound.Matches(unbound,true),"Pre-launch claim has no actual PID");
        var observation=binding with {Policy=EngineFeedPolicy.ObserveOnly};
        Assert.IsFalse(observation.Matches(binding,true),"Discovery-only session cannot upgrade mid-play");
    }

    [TestMethod]
    public void ApplyPreservesGeneratedLaunchLogNotStaleForm()
    {
        Assert.AreEqual("fresh-launch.jsonl",MainWindow.AutomaticLogForSave(null,true,true,
            EventAdapter.Generic,EventAdapter.Generic,"fresh-launch.jsonl"));
        Assert.AreEqual("fresh-launch.jsonl",MainWindow.AutomaticLogForSave("old-launch.jsonl",true,true,
            EventAdapter.Generic,EventAdapter.Generic,"fresh-launch.jsonl"));
        Assert.IsNull(MainWindow.AutomaticLogForSave("old-launch.jsonl",true,true,
            EventAdapter.Generic,EventAdapter.OpenAL,"fresh-launch.jsonl"));
        Assert.IsNull(MainWindow.AutomaticLogForSave("manual.jsonl",true,false,
            EventAdapter.Generic,EventAdapter.Generic,"manual.jsonl"));
        Assert.AreEqual("manual.jsonl",MainWindow.AutomaticLogForSave("manual.jsonl",false,true,
            EventAdapter.Generic,EventAdapter.Generic,"fresh-launch.jsonl"));
    }
}
