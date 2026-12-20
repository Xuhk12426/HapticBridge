using System.Buffers.Binary;
using HapticBridge.Audio.Wasapi;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class MobileDiagnosticStoreTests
{
    [TestMethod]
    public void ReplaysAreDeduplicatedAndDeviceReportsAreIsolated()
    {
        string folder = Path.Combine(Path.GetTempPath(), "hb-diagnostic-test-" + Guid.NewGuid());
        try
        {
            string path = Path.Combine(folder, "mobile.json");
            var store = new MobileDiagnosticStore(path);
            byte[] Event(long session, long sequence)
            {
                byte[] bytes = new byte[25];
                BinaryPrimitives.WriteInt64BigEndian(bytes, session);
                BinaryPrimitives.WriteInt64BigEndian(bytes.AsSpan(8), sequence);
                BinaryPrimitives.WriteInt64BigEndian(bytes.AsSpan(16), 1234);
                return bytes;
            }
            Assert.IsTrue(store.Accept("phone-a", Event(1, 1)));
            Assert.IsTrue(store.Accept("phone-a", Event(1, 1)));
            Assert.AreEqual(1, store.Report("phone-a").Length);
            store = new MobileDiagnosticStore(path);
            Assert.AreEqual(1, store.Report("phone-a").Length);
            Assert.AreEqual(0, store.Report("phone-b").Length);
            Assert.IsTrue(store.Accept("phone-b", Event(2, 1)));
            Assert.AreEqual(0, store.Report("phone-a").Length);
            Assert.IsFalse(store.Accept("phone-b", new byte[2]));
            Assert.IsTrue(store.Accept("phone-b", Event(3, 1)));
            Assert.IsTrue(store.Accept("phone-b", Event(4, 1)));
            Assert.AreEqual(2, store.Report("phone-b").Length);
            byte[] stop = Event(4, 2);
            stop[24] = 30;
            Assert.IsTrue(store.Accept("phone-b", stop));
            Assert.AreEqual(1, store.Report("phone-b").Length);
            byte[] metric = Event(5, 1);
            metric[24] = 23;
            BinaryPrimitives.WriteInt64BigEndian(metric.AsSpan(16), (1234L << 32) | 42);
            Assert.IsTrue(store.Accept("phone-b", metric));
            StringAssert.Contains(string.Join("\n", store.Report("phone-b")), "Stream packets = 42");
        }
        finally { if (Directory.Exists(folder)) Directory.Delete(folder, true); }
    }
}
