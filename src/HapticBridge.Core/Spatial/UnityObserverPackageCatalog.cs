namespace HapticBridge.Core.Spatial;

// Hashes of the independently built private Alpha candidate packages. No vendor
// libraries or game code are included in these packages. These pins authenticate
// only the exact staged archive/observer bytes, not runtime compatibility or
// an official publisher signature. Source-only checkouts do not include ZIPs.
public sealed record UnityObserverPackagePin(string EngineVersion,string Architecture,string FileName,string ArchiveSha256,string PluginSha256)
{
    public string? StagedPath(string controlledRoot)
    {
        try
        {
            string path=Path.Combine(controlledRoot,FileName);
            using var f=Files.OpenScopedRead(controlledRoot,path);
            if(f.Length is <1 or >4*1024*1024)return null;
            return Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(f))==ArchiveSha256?path:null;
        }
        catch(Exception e)when(e is IOException or UnauthorizedAccessException or InvalidDataException or ArgumentException){return null;}
    }
}
public static class UnityObserverPackageCatalog
{
    private const string Plugin2019="B7A79722B1F826D47F89AB71F431DB28DD6A4AB7B9C45FA5A602A0CC47F4B59B";
    private const string Plugin2022="E587E2C6FD1CDB178329C41D9B4543D1BA685DB38A9FC729C5F26CC89E3F82E6";
    private static readonly UnityObserverPackagePin[] Pins=[
        new("2019.4.40f1","ELF x64","HapticBridge.Mono-2019.4.40f1-linux-x64.zip","8C0679D293D0B36AF0F59D545FC37BD5B059FF1F3C28AA1C9219496FD54367F6","B37659A3E63FF033BED4D632A19C317329AAE870A0519B26D6AEDFBA15ED562B"),
        new("2019.4.40f1","Windows x64","HapticBridge.Mono-2019.4.40f1-windows-x64.zip","C80E2B4B1ED667A775A27BB624543750294D11BC0787CD234F726E09175B1B4D",Plugin2019),
        new("2022.3.5f1","ELF x64","HapticBridge.Mono-2022.3.5f1-linux-x64.zip","2BE10F7C9257F2BC9150370D76B9EB260A4F7E26DCC7F9703F2ABED11D4798B6",Plugin2022),
        new("2022.3.5f1","Windows x64","HapticBridge.Mono-2022.3.5f1-windows-x64.zip","F195FBD8304C4DC4FBD42770E88D38DA9944E4A87B4BA04793B9E20599215A46",Plugin2022)];
    // Deliberately empty until private, explicitly enabled candidate qualification.
    private static readonly UnityObserverPackagePin[] NextLaunchPins=[];
    public const bool NativeNextLaunchQualified=false;
    public static UnityObserverPackagePin? FindNextLaunchCandidate(RuntimeDiscovery runtime)
        =>runtime.Architecture=="Windows x64"&&runtime.UnityLayout is {Backend:"Mono",CandidateVersion:true,LoaderFilesPresent:true} layout&&
            runtime.Dependencies.Any(x=>x.Middleware=="Unity")?NextLaunchPins.SingleOrDefault(x=>x.EngineVersion==layout.Version):null;
    public static bool ApprovedNextLaunchInstalled(Game game)
    {
        var pin=FindNextLaunchCandidate(RuntimeAdapterDiscovery.InspectNative(game));
        return pin!=null&&UnityObserverPackage.VerifyInstalledCandidate(game,pin.ArchiveSha256,pin.PluginSha256);
    }
    public static UnityObserverPackagePin? Find(RuntimeDiscovery runtime)
        =>runtime.UnityLayout is {Backend:"Mono",CandidateVersion:true,LoaderFilesPresent:true} layout&&
            runtime.Dependencies.Any(x=>x.Middleware=="Unity")?Pins.SingleOrDefault(x=>x.Architecture==runtime.Architecture&&x.EngineVersion==layout.Version):null;
    public static bool ApprovedInstalled(Game game)
    {
        var pin=Find(RuntimeAdapterDiscovery.InspectNative(game));
        return pin!=null&&UnityObserverPackage.VerifyInstalledCandidate(game,pin.ArchiveSha256,pin.PluginSha256);
    }
}
