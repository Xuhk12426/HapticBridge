using System.Runtime.InteropServices;
using HapticBridge.Audio.Native;
using static HapticBridge.Audio.Wasapi.WasapiAudio;

namespace HapticBridge.Audio.Wasapi;

// Windows SDK mmdeviceapi.h and audioclientactivationparams.h. Include only the selected process tree.
// https://github.com/microsoft/Windows-classic-samples/tree/main/Samples/ApplicationLoopback
public static class ProcessLoopback
{
    [ComImport, Guid("72A22D78-CDE4-431D-B8CC-843A71199B6D"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IOperation
    {
        [PreserveSig] int GetActivateResult(out int status, [MarshalAs(UnmanagedType.IUnknown)] out object client);
    }
    [ComVisible(true), Guid("41D949AB-9862-444A-80F6-C261334DA5EB"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface ICompletion
    {
        [PreserveSig] int ActivateCompleted(IOperation operation);
    }
    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class Completion : ICompletion
    {
        internal TaskCompletionSource<bool> Done { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public int ActivateCompleted(IOperation operation) { Done.TrySetResult(true); return 0; }
    }
    [DllImport("Mmdevapi.dll", ExactSpelling = true, CharSet = CharSet.Unicode)]
    private static extern int ActivateAudioInterfaceAsync(string device, in Guid iid, nint parameters,
        ICompletion handler, out IOperation operation);

    public static Task Run(int pid, HapticPcmHandler submit, CancellationToken token) =>
        Task.Factory.StartNew(() => Capture(pid, submit, token), token, TaskCreationOptions.LongRunning, TaskScheduler.Default);

    private static unsafe void Capture(int pid, HapticPcmHandler submit, CancellationToken stop)
    {
        if (!OperatingSystem.IsWindowsVersionAtLeast(10, 0, 20348) || !Environment.Is64BitProcess || pid <= 0)
            throw new NotSupportedException("Game-only capture requires 64-bit Windows build 20348 or newer.");
        var done = new Completion();
        // VT_BLOB in x64 PROPVARIANT, AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK, INCLUDE_TARGET_PROCESS_TREE.
        int* parameters = stackalloc int[3] { 1, pid, 0 };
        long* variant = stackalloc long[3] { 65, 12, (long)parameters };
        Check(ActivateAudioInterfaceAsync(@"VAD\Process_Loopback", typeof(IAudioClient).GUID, (nint)variant, done, out var op), "activate game capture");
        try
        {
            if (!done.Done.Task.Wait(TimeSpan.FromSeconds(10), stop)) throw new IOException("Game capture activation timeout");
            Check(op.GetActivateResult(out int result, out var raw), "get activation result");
            Check(result, "activate process loopback");
            try
            {
                var client = (IAudioClient)raw;
                using var ready = new AutoResetEvent(false);
                ushort* wave = stackalloc ushort[9] { 1, 2, 48000, 0, 60928, 2, 4, 16, 0 };
                Check(client.Initialize(0, Loopback | EventCallback | 0x80000000, 0, 0, (nint)wave, 0), "initialize stereo process capture");
                Check(client.SetEventHandle(ready.SafeWaitHandle.DangerousGetHandle()), "register game capture event");
                Check(client.GetBufferSize(out uint capacity), "size process capture");
                Check(client.GetService(typeof(IAudioCaptureClient).GUID, out var service), "open game audio");
                try
                {
                    var capture = (IAudioCaptureClient)service;
                    var format = new HapticPcmFormat(48000, WasapiSampleEncoding.Pcm, 16);
                    var silence = new byte[checked((int)capacity * 4)];
                    WaitHandle[] events = [stop.WaitHandle, ready];
                    ReadCapturePacket consume = (bytes, packet) => submit(format, packet, bytes);
                    Check(client.Start(), "start process capture");
                    try
                    {
                        while (!stop.IsCancellationRequested && WaitHandle.WaitAny(events, 1000) != 0)
                            DrainCapture(capture, 4, capacity, silence, stop, consume);
                    }
                    finally { client.Stop(); }
                }
                finally { Marshal.ReleaseComObject(service); }
            }
            finally { Marshal.ReleaseComObject(raw); }
        }
        finally { Marshal.ReleaseComObject(op); GC.KeepAlive(done); }
    }
}
