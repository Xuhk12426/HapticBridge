using System.Globalization;
using HapticBridge.UI.Themes;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public class AppearancePreferenceTests
{
    [TestMethod]
    public void LegacyAppearanceAndNewSelectionsRemainReadable()
    {
        string path=Path.Combine(Path.GetTempPath(),"hb-appearance-"+Guid.NewGuid()+".txt");
        try
        {
            File.WriteAllLines(path,["Light","Blue"]);
            var old=new Appearance(path);
            Assert.AreEqual(ThemeChoice.Light,old.Theme);
            Assert.AreEqual(AccentChoice.Blue,old.Accent);
            Assert.AreEqual(Appearance.SystemFont,old.Font);
            Assert.AreEqual(LanguageChoice.System,old.Language);
            old.Save();
            Assert.AreEqual(4,File.ReadAllLines(path).Length);
            File.WriteAllLines(path,["Dark","Lagoon","Inter","SimplifiedChinese"]);
            var current=new Appearance(path);
            Assert.AreEqual("Inter",current.Font);
            Assert.AreEqual(LanguageChoice.SimplifiedChinese,current.Language);
            current.Save();
            CollectionAssert.AreEqual(new[]{"Dark","Lagoon","Inter","SimplifiedChinese"},File.ReadAllLines(path));
            File.WriteAllLines(path,["Dark","Lagoon","invalid#face","99"]);
            var invalid=new Appearance(path);
            Assert.AreEqual(Appearance.SystemFont,invalid.Font);
            Assert.AreEqual(LanguageChoice.System,invalid.Language);
            Assert.AreEqual(Appearance.SystemFont,Appearance.ChooseInstalledFont("Missing",[Appearance.SystemFont,"Inter"]));
            Assert.AreEqual("Inter",Appearance.ChooseInstalledFont("inter",[Appearance.SystemFont,"Inter"]));
        }
        finally { File.Delete(path); }
    }

    [TestMethod]
    public void ChinesePreferenceAndTraditionalLocaleFallback()
    {
        Assert.IsTrue(UiLocale.IsChinese(LanguageChoice.System,CultureInfo.GetCultureInfo("zh-CN")));
        Assert.IsFalse(UiLocale.IsChinese(LanguageChoice.System,CultureInfo.GetCultureInfo("zh-TW")));
        Assert.IsFalse(UiLocale.IsChinese(LanguageChoice.English,CultureInfo.GetCultureInfo("zh-CN")));
        Assert.IsTrue(UiLocale.IsChinese(LanguageChoice.SimplifiedChinese,CultureInfo.GetCultureInfo("en-US")));
        try {
            UiLocale.Initialize(LanguageChoice.SimplifiedChinese);
            Assert.AreEqual("游戏库",UiLocale.Text("Game library"));
            Assert.AreEqual("AI 自适应配置",UiLocale.Text("AI adaptive profiling"));
            Assert.AreEqual("Unknown log ID 123",UiLocale.Text("Unknown log ID 123"));
            Assert.AreEqual("手机已连接  ·  手柄就绪\n192.0.2.1",UiLocale.Display("Phone connected  ·  Controller ready\n192.0.2.1"));
            Assert.AreEqual("3 个游戏",UiLocale.Format("{0} games",3));
        } finally { UiLocale.Initialize(LanguageChoice.English); }
    }
}
