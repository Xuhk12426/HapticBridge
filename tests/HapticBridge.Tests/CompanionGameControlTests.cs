using HapticBridge.Audio.Wasapi;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class CompanionGameControlTests
{
    [TestMethod]
    public void QueuedCommandsLoseAuthorizationWhenTheirSessionEnds()
    {
        var enabled=CompanionGameControl.IsEnabledForDevice;
        var apply=CompanionGameControl.Apply;
        try
        {
            using var session=new CancellationTokenSource();
            CompanionGameControl.Update? queued=null;
            CompanionGameControl.IsEnabledForDevice=_=>true;
            CompanionGameControl.Apply=u=>{queued=u;return true;};
            Assert.IsTrue(CompanionGameControl.TryApplyAuthenticated("paired-phone","steam-42",.5,true,1,true,session.Token));
            Assert.IsTrue(queued!.IsAuthorized);
            session.Cancel();
            Assert.IsFalse(queued.IsAuthorized);
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("paired-phone","steam-42",.5,true,2,false,session.Token));
            using var replacement=new CancellationTokenSource();
            Assert.IsTrue(CompanionGameControl.TryApplyAuthenticated("paired-phone","steam-42",.5,true,3,false,replacement.Token));
            Assert.IsTrue(queued!.IsAuthorized);
            CompanionGameControl.IsEnabledForDevice=_=>false;
            Assert.IsFalse(queued.IsAuthorized);
        }
        finally { CompanionGameControl.IsEnabledForDevice=enabled;CompanionGameControl.Apply=apply; }
    }

    [TestMethod]
    public void CatalogBoundsAndRevocationAreExplicit()
    {
        var oldEnabled=CompanionGameControl.IsEnabledForDevice;
        var oldCatalog=CompanionGameControl.GetCatalogForDevice;
        try
        {
            CompanionGameControl.IsEnabledForDevice=id=>id=="allowed";
            CompanionGameControl.GetCatalogForDevice=_=>Enumerable.Range(1,60).Select(i=>
                new CompanionGameControl.Entry("steam-"+i,new string('x',96),new string('y',96),true)).ToArray();
            var frame=CompanionGameControl.CatalogFrame("allowed");
            Assert.AreEqual(1L,System.Buffers.Binary.BinaryPrimitives.ReadInt64BigEndian(frame.AsSpan(8)));
            Assert.IsTrue(frame[18]>0 && frame[18]<48);
            Assert.IsTrue(System.Buffers.Binary.BinaryPrimitives.ReadUInt16BigEndian(frame.AsSpan(16))<=958);
            var revoked=CompanionGameControl.CatalogFrame("other");
            Assert.AreEqual(0,revoked[18]);
            Assert.AreEqual(0L,System.Buffers.Binary.BinaryPrimitives.ReadInt64BigEndian(revoked.AsSpan(8)));
        }
        finally {CompanionGameControl.IsEnabledForDevice=oldEnabled;CompanionGameControl.GetCatalogForDevice=oldCatalog;}
    }

    [TestMethod]
    public void CurrentSettingsAreOnlyAddedForVersionNine()
    {
        var enabled=CompanionGameControl.IsEnabledForDevice;
        var catalog=CompanionGameControl.GetCatalogForDevice;
        try
        {
            CompanionGameControl.IsEnabledForDevice=_=>true;
            CompanionGameControl.GetCatalogForDevice=_=>[new("steam-42","Fixture","Ready",true,73,CompanionGameControl.PlaybackMode.LocalSpatial)];
            byte[] old=CompanionGameControl.CatalogFrame("allowed"),current=CompanionGameControl.CatalogFrame("allowed",true);
            Assert.AreEqual((byte)'s',old[23]);
            Assert.AreEqual((byte)73,current[23]);Assert.AreEqual((byte)2,current[24]);Assert.AreEqual((byte)'s',current[25]);
            CompanionGameControl.GetCatalogForDevice=_=>[new("steam-42","Fixture","Ready",true,101,CompanionGameControl.PlaybackMode.Off)];
            current=CompanionGameControl.CatalogFrame("allowed",true);
            Assert.AreEqual((byte)255,current[23]);Assert.AreEqual((byte)255,current[24]);
        }
        finally{CompanionGameControl.IsEnabledForDevice=enabled;CompanionGameControl.GetCatalogForDevice=catalog;}
    }

    [TestMethod]
    public void AppliesOnlyBoundedCommandsAfterTransportDelegateAccepts()
    {
        var received = new List<CompanionGameControl.Update>();
        var enabled=CompanionGameControl.IsEnabledForDevice;
        var previous = CompanionGameControl.Apply;
        try
        {
            CompanionGameControl.IsEnabledForDevice = id => id=="paired-phone";
            CompanionGameControl.Apply = update => { received.Add(update); return true; };
            Assert.IsTrue(CompanionGameControl.TryApplyAuthenticated("paired-phone", "steam-42", .6, true, 1));
            Assert.AreEqual(1, received.Count);
            Assert.AreEqual("steam-42", received[0].GameId);
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("paired-phone", "../profile", .6, true, 2));
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("paired-phone", "steam-42", double.NaN, true, 2));
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("paired-phone", "steam-42", 1.01, true, 2));
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("paired-phone", "steam-42", .6, true, -1));
            CompanionGameControl.Apply = _ => false;
            Assert.IsFalse(CompanionGameControl.TryApplyAuthenticated("paired-phone", "steam-42", .6, false, 2));
            Assert.AreEqual(1, received.Count);
        }
        finally { CompanionGameControl.IsEnabledForDevice=enabled; CompanionGameControl.Apply = previous; }
    }
}
