using System.Runtime.InteropServices;
namespace Celeste64;
// Test-only driver of the actual SDL keyboard event path, never Audio.Play.
internal static class HapticGameplayInput
{
    private static int frame;
    private static readonly bool mirror = Environment.GetEnvironmentVariable("HB_GAMEPLAY_MIRROR") == "1";
    [StructLayout(LayoutKind.Explicit, Size=56)] private struct SdlEvent
    {
        [FieldOffset(0)] public uint Type;
        [FieldOffset(12)] public byte State;
        [FieldOffset(16)] public int Scancode;
        [FieldOffset(20)] public int Keycode;
    }
    [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int Push(ref SdlEvent e);
    private static readonly Push SDL_PushEvent=Marshal.GetDelegateForFunctionPointer<Push>(NativeLibrary.GetExport(NativeLibrary.Load(Path.Combine(AppContext.BaseDirectory,"runtimes/linux-x64/native/libFosterPlatform.so")),"SDL_PushEvent"));
    private static void Key(int scan,int key,bool down)
    {
        var e=new SdlEvent{Type=down?0x300u:0x301u,State=down?(byte)1:(byte)0,Scancode=scan,Keycode=key};
        if(SDL_PushEvent(ref e)!=1) Console.WriteLine("HB input rejected");
    }
    public static void Tick(World world)
    {
        frame++;
        if(frame==1)Console.WriteLine("HB real Forsaken City world entered");
        int phase=frame%90;
        if(frame>60&&frame<570)
        {
            if(phase==1)Key(6,99,true); // C jump
            if(phase==9)Key(6,99,false);
            if(phase==(mirror?13:27))Key(27,120,true); // X dash
            if(phase==(mirror?21:35))Key(27,120,false);
            if(phase==40) { bool right=(frame%180<90) != mirror; Key(right?79:80,right?1073741903:1073741904,true); }
            if(phase==70) {Key(79,1073741903,false);Key(80,1073741904,false);}
            if(phase==73)Key(mirror?7:4,mirror?100:97,true); // A camera turn
            if(phase==85)Key(mirror?7:4,mirror?100:97,false);
        }
        if(frame%60==0 && world.Get<Player>() is {} p)Console.WriteLine($"HB gameplay frame={frame} pos={p.Position} move={Controls.Move.Value} jump={Controls.Jump.Down}");
        if(frame>=600)App.Exit();
    }
}
