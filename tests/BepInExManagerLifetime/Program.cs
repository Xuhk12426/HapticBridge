using HapticBridge.Core.Spatial;
using System.Security.Cryptography;
using System.Text;
static void Check(bool ok,string why){if(!ok)throw new InvalidOperationException(why);}
var root=Directory.CreateTempSubdirectory("hb-manager-preflight");
try
{
    string configDir=Directory.CreateDirectory(Path.Combine(root.FullName,"BepInEx","config")).FullName;
    string config=Path.Combine(configDir,"BepInEx.cfg");
    void Test(string text,BepInExManagerLifetimeSetting expected)
    {
        File.WriteAllText(config,text,new UTF8Encoding(true));
        byte[] original=File.ReadAllBytes(config);
        Check(BepInExManagerLifetime.ReadConfig(root.FullName)==expected,"Config preflight result "+expected);
        Check(File.ReadAllBytes(config).SequenceEqual(original),"Read-only preflight changed configuration");
    }
    Test("# header\r\n[Chainloader]\r\n# setting\r\nHideManagerGameObject = true\r\n[Other]\r\nOtherSetting = 1\r\n",BepInExManagerLifetimeSetting.Enabled);
    Test("[Chainloader]\nHideManagerGameObject = false\n",BepInExManagerLifetimeSetting.Disabled);
    Test("[Chainloader]\nOther = true\n[Other]\nHideManagerGameObject = true\n",BepInExManagerLifetimeSetting.DefaultDisabled);
    Test("[chainloader]\nHideManagerGameObject = true\n",BepInExManagerLifetimeSetting.DefaultDisabled);
    Test("[Chainloader]\nhidemanagergameobject = true\n",BepInExManagerLifetimeSetting.DefaultDisabled);
    Test("[Chainloader]\nHideManagerGameObject = true\nHideManagerGameObject = false\n",BepInExManagerLifetimeSetting.Unavailable);
    Test("[Chainloader]\nOther=true\n[Chainloader]\nHideManagerGameObject=true\n",BepInExManagerLifetimeSetting.Unavailable);
    Test("[Chainloader]\nHideManagerGameObject = yes\n",BepInExManagerLifetimeSetting.Unavailable);
    Test("[Chainloader]\nHideManagerGameObject = true # inline comment\n",BepInExManagerLifetimeSetting.Unavailable);
    Test("[Chainloader\nHideManagerGameObject = true\n",BepInExManagerLifetimeSetting.Unavailable);
    Test("[Chainloader]\nHideManagerGameObject = true\0\n",BepInExManagerLifetimeSetting.Unavailable);
    Test("[ Chainloader ]\nHideManagerGameObject = true\n",BepInExManagerLifetimeSetting.Unavailable);
    Test("# only comment\n",BepInExManagerLifetimeSetting.Unavailable);
    Test(new string('x',65537),BepInExManagerLifetimeSetting.Unavailable);
    File.WriteAllBytes(config,[0xff,0xff]);Check(BepInExManagerLifetime.ReadConfig(root.FullName)==BepInExManagerLifetimeSetting.Unavailable,"bad UTF-8");
    File.Delete(config);
    Check(BepInExManagerLifetime.ReadConfig(root.FullName)==BepInExManagerLifetimeSetting.Unavailable,"missing config");
    if(OperatingSystem.IsLinux())
    {
        string other=Path.Combine(root.FullName,"other.cfg");File.WriteAllText(other,"[Chainloader]\nHideManagerGameObject=true\n");
        File.CreateSymbolicLink(config,other);
        Check(BepInExManagerLifetime.ReadConfig(root.FullName)==BepInExManagerLifetimeSetting.Unavailable,"linked config");
        File.Delete(config);Directory.Delete(configDir);
        string otherDir=Directory.CreateDirectory(Path.Combine(root.FullName,"other")).FullName;
        File.Copy(other,Path.Combine(otherDir,"BepInEx.cfg"));
        Directory.CreateSymbolicLink(configDir,otherDir);
        Check(BepInExManagerLifetime.ReadConfig(root.FullName)==BepInExManagerLifetimeSetting.Unavailable,"linked parent");
        Directory.Delete(configDir);
        Directory.CreateDirectory(configDir);
    }
    if(args.Length==1)
    {
        var game=Game.Manual(Path.GetFullPath(args[0]));
        var actual=Path.Combine(game.Folder!,"BepInEx","config","BepInEx.cfg");
        byte[] before=SHA256.HashData(File.ReadAllBytes(actual));
        var state=BepInExManagerLifetime.Inspect(game);
        Check(state is BepInExManagerLifetimeSetting.Enabled or BepInExManagerLifetimeSetting.Disabled,"actual exact BepInEx assembly/config state");
        Check(SHA256.HashData(File.ReadAllBytes(actual)).SequenceEqual(before),"stock config changed");
        Console.WriteLine("Actual authorized loader setting: "+state+" (read-only, not live qualification)");
    }
    Console.WriteLine("PASS BepInEx manager lifetime preflight: exact documented syntax, missing/invalid/ambiguous/linked/oversized configs and no writes.");
}
finally{Directory.Delete(root.FullName,true);}
