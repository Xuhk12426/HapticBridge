// Behavioral model solely to verify the bridge's call ordering and failure
// handling. Tests with real managed wrappers are separate.
using System;
namespace FMOD
{
    public enum RESULT{OK,ERROR}
    public static class VERSION{public const uint number=0x00020315;}
    public static class Model
    {
        public static uint LoadedVersion;
        public static bool GroupReady,DifferentCore,MissingGetter,Valid;
        public static int GetterCalls,VersionCalls;
        public static void Reset()
        {
            LoadedVersion=VERSION.number;GroupReady=true;DifferentCore=MissingGetter=false;Valid=true;
            GetterCalls=VersionCalls=0;
        }
    }
    public struct System
    {
        public IntPtr handle;
        public bool hasHandle()=>handle!=IntPtr.Zero;
        public RESULT getVersion(out uint version){Model.VersionCalls++;version=Model.LoadedVersion;return RESULT.OK;}
    }
    public struct ChannelGroup
    {
        public bool hasHandle()=>Model.GroupReady;
        public RESULT getSystemObject(out System core){core=new System{handle=(IntPtr)1};return RESULT.OK;}
    }
}
namespace FMOD.Studio
{
    public struct System
    {
        public IntPtr handle;
        public bool hasHandle()=>handle!=IntPtr.Zero;
        public bool isValid()=>hasHandle()&&Model.Valid;
        public RESULT getCoreSystem(out FMOD.System core)
        {
            core=new FMOD.System{handle=(IntPtr)(Model.DifferentCore?2:1)};
            return RESULT.OK;
        }
    }
    public struct EventInstance
    {
        public IntPtr handle;
        public bool hasHandle()=>handle!=IntPtr.Zero;
        public bool isValid()=>hasHandle()&&Model.Valid;
        public RESULT getChannelGroup(out ChannelGroup group)
        {
            group=new ChannelGroup();return Model.GroupReady?RESULT.OK:RESULT.ERROR;
        }
        public RESULT getSystem(out System studio)
        {
            Model.GetterCalls++;
            if(Model.MissingGetter)throw new EntryPointNotFoundException();
            if(Model.VersionCalls!=1)throw new Exception("Modern getter called before version verification");
            studio=new System{handle=(IntPtr)3};return RESULT.OK;
        }
    }
}
