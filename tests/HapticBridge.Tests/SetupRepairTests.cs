using System.Text.Json;
using HapticBridge.Setup.Backups;
using HapticBridge.Setup.Engine;
using HapticBridge.Setup.HidHide;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class SetupRepairTests
{
    private const string HidHideApplication = @"\Device\HarddiskVolume3\HapticBridge\HapticBridge.exe";
    private const string OtherHidHideApplication = @"\Device\HarddiskVolume3\Tools\Other.exe";
    private static string NewFixtureDirectory() => Directory.CreateTempSubdirectory("HapticBridge-setup-").FullName;

    [TestMethod]
    [DataRow(false)]
    [DataRow(true)]
    public void HidHideRepairChangesOnlyThisExecutableAndKeepsTheOriginalList(bool inverse)
    {
        string root = NewFixtureDirectory();
        var session = new HidHideFixture
        {
            IsInverse = inverse,
            Applications = inverse ? [OtherHidHideApplication, HidHideApplication] : [OtherHidHideApplication]
        };
        string[] original = session.Applications;
        var backups = new ConfigurationBackupService(root);
        var hidHide = CreateHidHide(backups, session);
        var engine = new SetupRepairEngine(hidHide);

        var plan = engine.InspectHidHide();
        Assert.IsTrue(plan.HasHidHideRepair);
        Assert.AreEqual(0, session.Writes);
        Assert.IsEmpty(Directory.GetFiles(root));

        var item = engine.Apply(plan, onlyHidHide: true).Single(row => row.Component == "HidHide");
        Assert.AreEqual(SetupRepairState.Verified, item.State);
        Assert.AreEqual(1, session.Writes);
        CollectionAssert.AreEqual(inverse ? new[] { OtherHidHideApplication } : new[] { OtherHidHideApplication, HidHideApplication },
            session.Applications);
        using var saved = JsonDocument.Parse(File.ReadAllText(item.BackupPaths));
        CollectionAssert.AreEqual(original, saved.RootElement.GetProperty("Applications").Deserialize<string[]>());
        Assert.IsFalse(engine.InspectHidHide().HasHidHideRepair);
        engine.Apply(plan, onlyHidHide: true);
        Assert.AreEqual(1, session.Writes, "Reapplying an approved repair must be idempotent.");
    }

    [TestMethod]
    public void HidHideRefusesAChangedModeAndRequiresABackupBeforeWriting()
    {
        string root = NewFixtureDirectory();
        var session = new HidHideFixture { IsInverse = true, Applications = [HidHideApplication] };
        var hidHide = CreateHidHide(new ConfigurationBackupService(root), session);

        Assert.ThrowsExactly<IOException>(() => hidHide.AllowAccess(approvedInverse: false));
        Assert.AreEqual(0, session.Writes);

        string invalidBackupRoot = Path.Combine(root, "file-at-backup-root");
        File.WriteAllText(invalidBackupRoot, "");
        hidHide = CreateHidHide(new ConfigurationBackupService(invalidBackupRoot), session);
        Assert.ThrowsExactly<IOException>(() => hidHide.AllowAccess(approvedInverse: true));
        Assert.AreEqual(0, session.Writes);
    }

    [TestMethod]
    public void HidHideReadbackMustRetainOtherApplications()
    {
        var session = new HidHideFixture { Applications = [OtherHidHideApplication], DropOtherEntriesOnWrite = true };
        var hidHide = CreateHidHide(new ConfigurationBackupService(NewFixtureDirectory()), session);

        var result = hidHide.AllowAccess(approvedInverse: false);
        Assert.IsFalse(result.Verified);
        Assert.IsTrue(File.Exists(result.BackupPath));
    }

    private static HidHideAccessService CreateHidHide(ConfigurationBackupService backups, HidHideFixture session) =>
        new(backups, @"C:\HapticBridge\HapticBridge.exe", () => session, () => HidHideApplication);

    private sealed class HidHideFixture : IHidHideSession
    {
        public bool IsHidingEnabled => true;
        public bool IsInverse { get; init; }
        public string[] Applications { get; set; } = [];
        public bool DropOtherEntriesOnWrite { get; init; }
        public int Writes { get; private set; }
        public string[] ReadApplications() => Applications;
        public void WriteApplications(string[] applications)
        {
            Writes++;
            Applications = DropOtherEntriesOnWrite ? [HidHideApplication] : applications;
        }
        public void Dispose() { }
    }

}
