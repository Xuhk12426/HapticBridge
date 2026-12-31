using System.Runtime.InteropServices;
using HapticBridge.Core.Spatial;

// Never loaded or invoked by the discovery regression. The compiled PE
// contains actual P/Invoke metadata and a real matching project AssemblyRef.
public static class Plugin
{
    public static string AppProjectName(Game game)=>game.Id;
    [DllImport("fmodstudio",EntryPoint="FMOD_Studio_System_Create")]
    private static extern int DeclarationOnly();
}
