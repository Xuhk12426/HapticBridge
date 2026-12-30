namespace HapticBridge.Audio.Wasapi;

/// <summary>Recent processing/ownership evidence for the UI. Never changes
/// the renderer, output gain, arbitration or device route.</summary>
public sealed class SpatialPlaybackTelemetry
{
    public enum Path { None, Engine, Stereo, LegacyStereo }
    private long stereoAt=-1,outputAt=-1;
    private int outputPath,nativeOwned;
    public bool NativeOwned=>Volatile.Read(ref nativeOwned)!=0;
    public void Reset()
    {
        Volatile.Write(ref stereoAt,-1);Volatile.Write(ref outputAt,-1);
        Volatile.Write(ref outputPath,(int)Path.None);Volatile.Write(ref nativeOwned,0);
    }
    public void ObserveStereo(long now)=>Volatile.Write(ref stereoAt,now);
    public bool StereoRecent(long now)
    {
        long observed=Volatile.Read(ref stereoAt);
        return observed>=0&&now>=observed&&now-observed<=750;
    }
    public void ObserveOutput(bool engineOwned,bool legacy,long now)
    {
        var path=engineOwned?Path.Engine:StereoRecent(now)?(legacy?Path.LegacyStereo:Path.Stereo):Path.None;
        Volatile.Write(ref outputPath,(int)path);
        Volatile.Write(ref outputAt,now);
    }
    public Path RecentPath(long now)
    {
        long observed=Volatile.Read(ref outputAt);
        return observed>=0&&now>=observed&&now-observed<=750?(Path)Volatile.Read(ref outputPath):Path.None;
    }
    public void ObserveNativeOwnership(bool occupied)=>Volatile.Write(ref nativeOwned,occupied?1:0);
}
