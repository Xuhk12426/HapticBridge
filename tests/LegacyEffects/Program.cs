using System;
using System.Threading;
using HapticBridge.AuthorizedLegacy;
class Program
{
    static int Main(string[] args)
    {
        if(args.Length!=1)return 2;
        using(var feed=new LegacyEffectFeed(args[0]))using(var voice=feed.CreateVoice("fixture.unity.effect",PhysicalEffect.Impact))
        {
            feed.Pulse();var spectrum=new double[14];spectrum[11]=1;
            if(!voice.Update(.2,1,1,spectrum))return 3;
            spectrum[11]=0;spectrum[0]=1; // sender must own a snapshot
            Thread.Sleep(30);voice.Stop();Thread.Sleep(30);
            if(feed.Failed||feed.Dropped!=0)return 4;
        }
        Console.WriteLine("PASS portable C# 7.3 legacy managed producer; not Unity SDK/runtime");return 0;
    }
}
