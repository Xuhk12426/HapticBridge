using HapticBridge.Integrations.Apollo;
using HapticBridge.Integrations.VIIPER;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class ViiperV5InputFrameTests
{
    [TestMethod]
    public void WritesMappedInputAndIeeeChecksumForInstalledFork()
    {
        var input = new Ds4ReportEx
        {
            ThumbLX = 0, ThumbLY = 128, ThumbRX = 255, ThumbRY = 129, Buttons = 0x0721, SpecialButtons = 3,
            TriggerL = 23, TriggerR = 250, Touch1X = 321, Touch1Y = 456, Touch1Active = true, Touch1TrackingId = 17,
            Touch2X = 654, Touch2Y = 789, Touch2TrackingId = 47,
            GyroX = -1724, GyroY = 401, GyroZ = -33, AccelX = 8192, AccelY = -16, AccelZ = 27
        };
        byte[] bytes = new byte[ViiperV5InputFrame.Size];
        ViiperV5InputFrame.Write(input, 0x01020304, bytes);

        const string expected = "5650434D0501210004030201181B13F680007F01200703000917FA4101C801118E021503AF44F99101DFFF0020F0FF1B00";
        Assert.AreEqual(expected, Convert.ToHexString(bytes));
    }

    [TestMethod]
    public void RejectsTruncatedFrameAndReservedDpadValue()
    {
        var input = Ds4ReportEx.CreateDefault();
        Assert.ThrowsException<ArgumentException>(() => ViiperV5InputFrame.Write(input, 0, new byte[48]));
        input.Buttons = 9;
        Assert.ThrowsException<ArgumentException>(() =>
            ViiperV5InputFrame.Write(input, 0, new byte[ViiperV5InputFrame.Size]));
    }
    [TestMethod]
    public void StandardControllerExactWireStateAndNeutral()
    {
        var state=Ds4ReportEx.CreateDefault();
        state.Buttons=0x93f1; state.SpecialButtons=1;
        state.ThumbLX=0;state.ThumbLY=255;state.ThumbRX=255;state.ThumbRY=0;
        state.TriggerL=23;state.TriggerR=250;
        byte[] frame=new byte[ViiperXboxInputFrame.Bytes];
        ViiperXboxInputFrame.Write(state,frame);
        // VIIPER xbox360: buttons u32, triggers, LX/LY/RX/RY i16, six reserved.
        Assert.AreEqual("A9F7000017FA00800080FF7FFF7F000000000000",Convert.ToHexString(frame));
        ViiperXboxInputFrame.Write(Ds4ReportEx.CreateDefault(),frame);
        Assert.IsTrue(frame.All(x=>x==0));
        state.Buttons=9;
        Assert.ThrowsException<ArgumentException>(()=>ViiperXboxInputFrame.Write(state,frame));
    }
    [TestMethod]
    public async Task ActualPinnedViiperOwnsStandardControllerAndReleasesBus()
    {
        string? exe=Environment.GetEnvironmentVariable("HB_VIIPER_LINUX");
        if(exe==null){Assert.Inconclusive("Requires exact private VIIPER Linux release.");return;}
        if(!OperatingSystem.IsLinux()){Assert.Inconclusive("Linux API qualification only.");return;}
        var temp=Directory.CreateTempSubdirectory("hb-viiper-xinput-");
        string config=Path.Combine(temp.FullName,"config.json"),key=Path.Combine(temp.FullName,"key");
        File.WriteAllText(config,"{}");
        File.WriteAllText(key,Convert.ToHexString(System.Security.Cryptography.RandomNumberGenerator.GetBytes(32)));
        var start=new System.Diagnostics.ProcessStartInfo(exe){UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardError=true};
        foreach(string arg in new[]{"--config-only","--config",config,"server","--key-file",key,
            "--usb.addr=127.0.0.1:3241","--api.addr=127.0.0.1:3242","--api.require-local-host-auth=false","--api.auto-attach-local-client=false"})
            start.ArgumentList.Add(arg);
        using var proc=System.Diagnostics.Process.Start(start)!;var stdout=proc.StandardOutput.ReadToEndAsync();var stderr=proc.StandardError.ReadToEndAsync();
        using var deadline=new CancellationTokenSource(TimeSpan.FromSeconds(12));
        try{
            while(true){
                if(proc.HasExited)Assert.Fail("Pinned private VIIPER failed: "+await stderr+await stdout);
                try{using var ping=await Request("ping",deadline.Token);Assert.AreEqual("VIIPER",ping.RootElement.GetProperty("server").GetString());break;}
                catch(System.Net.Sockets.SocketException){await Task.Delay(40,deadline.Token);}
            }
            var bridge=new ViiperControllerBridge(true);
            using(bridge){
                var task=bridge.StartAsync();
                while(!bridge.IsConnected&&!task.IsCompleted)await Task.Delay(20,deadline.Token);
                Assert.IsTrue(bridge.IsConnected,bridge.Status);
                using(var bus=await Request("bus/list",deadline.Token)){
                    Assert.AreEqual(1,bus.RootElement.GetProperty("buses").GetArrayLength());
                    Console.WriteLine(bus.RootElement.GetRawText());
                }
                var state=Ds4ReportEx.CreateDefault();state.Buttons=(ushort)(0x20|8);state.ThumbLX=255;
                Assert.IsTrue(bridge.SubmitDs4Report(state));await Task.Delay(300,deadline.Token);
                bridge.Disconnect();await task.WaitAsync(deadline.Token);
                Assert.IsFalse(bridge.IsConnected);
                using(var bus=await Request("bus/list",deadline.Token))
                    Assert.AreEqual(0,bus.RootElement.GetProperty("buses").GetArrayLength(),"Owned virtual controller must be removed.");
                Console.WriteLine("ACTUAL_VIIPER_STANDARD_OK "+bridge.Status);
            }
        }finally{if(!proc.HasExited){proc.Kill(true);await proc.WaitForExitAsync();}temp.Delete(true);}
        static async Task<System.Text.Json.JsonDocument> Request(string command,CancellationToken token){
            using var client=new System.Net.Sockets.TcpClient();await client.ConnectAsync(System.Net.IPAddress.Loopback,3242,token);
            await using var stream=client.GetStream();await stream.WriteAsync(System.Text.Encoding.ASCII.GetBytes(command+"\0"),token);
            using var bytes=new MemoryStream();await stream.CopyToAsync(bytes,token);
            return System.Text.Json.JsonDocument.Parse(bytes.ToArray());
        }
    }
}
