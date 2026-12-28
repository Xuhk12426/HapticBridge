using System.Runtime.InteropServices;
using HapticBridge.Audio.Native;
using static HapticBridge.Audio.Wasapi.WasapiAudio;

namespace HapticBridge.Audio.Wasapi;

// AudioPolicy.h. Never monitor the local render stream by feeding its own loopback back into the gate.
internal sealed class NativeSessions
{
    internal volatile bool Occupied = true;
    internal async Task Monitor(string endpoint, CancellationToken stop)
    {
        while (!stop.IsCancellationRequested)
        {
            Occupied = OtherSessionActive(endpoint);
            await Task.Delay(75, stop).ConfigureAwait(false);
        }
    }

    private static bool OtherSessionActive(string endpoint)
    {
        var devices = (IMMDeviceEnumerator)new MMDeviceEnumeratorComObject();
        try
        {
            Check(devices.GetDevice(endpoint, out var device), "find controller");
            try
            {
                Guid iid = typeof(IManager).GUID;
                Check(device.Activate(ref iid, 1, 0, out var manager), "open controller session manager");
                try
                {
                    Check(((IManager)manager).GetSessionEnumerator(out var sessions), "enumerate controller sessions");
                    try
                    {
                        Check(sessions.GetCount(out int count), "count sessions");
                        for (int i = 0; i < count; i++)
                        {
                            Check(sessions.GetSession(i, out var raw), "query session");
                            try
                            {
                                var control = (IControl)raw;
                                Check(control.GetState(out int state), "read controller session state");
                                if (state == 1 && (control.GetProcessId(out uint pid) != 0 || pid != Environment.ProcessId)) return true;
                            }
                            finally { Marshal.ReleaseComObject(raw); }
                        }
                        return false;
                    }
                    finally { Marshal.ReleaseComObject(sessions); }
                }
                finally { Marshal.ReleaseComObject(manager); }
            }
            finally { Marshal.ReleaseComObject(device); }
        }
        finally { Marshal.ReleaseComObject(devices); }
    }
    [ComImport, Guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IManager
    {
        void GetAudioSessionControl(); void GetSimpleAudioVolume();
        [PreserveSig] int GetSessionEnumerator(out ISessions sessions);
    }
    [ComImport, Guid("E2F5BB11-0570-40CA-ACDD-3AA01277DEE8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface ISessions
    {
        [PreserveSig] int GetCount(out int count);
        [PreserveSig] int GetSession(int index, [MarshalAs(UnmanagedType.IUnknown)] out object session);
    }
    [ComImport, Guid("bfb7ff88-7239-4fc9-8fa2-07c950be9c6d"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IControl
    {
        [PreserveSig] int GetState(out int state);
        void GetDisplayName(); void SetDisplayName(); void GetIconPath(); void SetIconPath();
        void GetGroupingParam(); void SetGroupingParam(); void RegisterAudioSessionNotification();
        void UnregisterAudioSessionNotification(); void GetSessionIdentifier(); void GetSessionInstanceIdentifier();
        [PreserveSig] int GetProcessId(out uint pid);
    }
}
