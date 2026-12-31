using HapticBridge.Core.Spatial;
using HapticBridge.UI.Views;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class DeterministicProfilingSetupTests
{
    [TestMethod]
    public void OptionalProfilingPreflightRequiresCurrentAuthorizedEngineBeforePackage()
    {
        var root=Directory.CreateTempSubdirectory("hb-optional-setup-");
        try
        {
            string exe=Path.Combine(root.FullName,"game.exe");
            File.WriteAllText(exe,"Fixture only, not executed.");
            string descriptor=Path.Combine(root.FullName,AuthorizedGameDescriptor.FileName);
            var declared=new AuthorizedGameDescriptor(1,EventAdapter.FmodStudio,false,[],
                "Fixture engine","FMOD Studio 2.02.18");
            Files.Save(descriptor,declared);
            var game=Game.Manual(exe);
            Capabilities Check(Game selected,ProfileRoute route=ProfileRoute.Engine,bool automatic=true,
                EventAdapter? adapter=EventAdapter.FmodStudio,string? log=null)
                =>MainWindow.CheckOptionalProfilingTarget(selected,route,automatic,adapter,log,false,"Mobile PCM",false);
            // No model or runtime is part of the fixture. Authorized engine
            // configuration is evidence only and does not require AI.
            Assert.IsFalse(LocalWorker.Alive);
            var result=Check(game);
            Assert.AreEqual(EventAdapter.FmodStudio,result.EngineFeed);
            Assert.IsNotNull(result.DeclaredExporter);
            Assert.IsNull(result.RuntimeAdapter);
            Assert.IsFalse(LocalWorker.Alive);
            Assert.ThrowsException<InvalidOperationException>(()=>Check(game,ProfileRoute.MixedStereo));
            Assert.ThrowsException<InvalidOperationException>(()=>Check(Game.Desktop));
            Assert.ThrowsException<InvalidDataException>(()=>Check(game,adapter:EventAdapter.OpenAL));
            Assert.ThrowsException<InvalidOperationException>(()=>Check(game,automatic:false));
            // Manual authorized log path is checked independently of model
            // presence. Loss of the file must not suggest installing one.
            string feed=Path.Combine(root.FullName,"controlled.jsonl");
            File.WriteAllText(feed,"");
            Assert.AreEqual(EventAdapter.FmodStudio,Check(game,automatic:false,log:feed).EngineFeed);
            Assert.IsTrue(Check(game,automatic:false,adapter:null,log:feed).DigLog);
            File.Delete(feed);
            Assert.ThrowsException<InvalidOperationException>(()=>Check(game,automatic:false,log:feed));
            // A changed descriptor is part of exact build identity. No
            // freshly installed weights would make it a valid target.
            Files.Save(descriptor,declared with {MiddlewareVersion="FMOD Studio 2.04.00"});
            Assert.ThrowsException<IOException>(()=>Check(game));
            var current=Game.Manual(exe);
            Assert.AreEqual("FMOD Studio 2.04.00",Check(current).DeclaredExporter!.MiddlewareVersion);
            File.Delete(descriptor);
            var noExporter=Game.Manual(exe);
            Assert.ThrowsException<InvalidDataException>(()=>Check(noExporter));
            Assert.IsFalse(LocalWorker.Alive);
        }
        finally{root.Delete(true);}
    }
}
