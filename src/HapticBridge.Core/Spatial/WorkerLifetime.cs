using Microsoft.Win32.SafeHandles;
using System.Runtime.InteropServices;
using System.Diagnostics;

namespace HapticBridge.Core.Spatial;

// Keep the optional child in a private Windows job. If the UI dies, closing the last
// handle terminates the job even when normal disposal cannot run.
internal static class WorkerLifetime
{
    [StructLayout(LayoutKind.Sequential)]
    private struct Limits
    {
        public long ProcessTime, JobTime;
        public uint Flags;
        public nuint Minimum, Maximum;
        public uint Processes;
        public nuint Affinity;
        public uint Priority, Schedule;
        public ulong Reads, Writes, Other, ReadBytes, WriteBytes, OtherBytes;
        public nuint ProcessMemory, JobMemory, PeakProcessMemory, PeakJobMemory;
    }
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern SafeFileHandle CreateJobObjectW(nint attributes, nint name);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool SetInformationJobObject(SafeFileHandle job, int type, ref Limits limits, int bytes);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool AssignProcessToJobObject(SafeFileHandle job, SafeProcessHandle process);
    internal static SafeFileHandle Attach(Process process)
    {
        var job = CreateJobObjectW(0, 0);
        const uint killOnClose = 0x2000, limitProcessCount = 8;
        var limits = new Limits { Flags = killOnClose | limitProcessCount, Processes = 1 };
        if (job.IsInvalid || !SetInformationJobObject(job, 9, ref limits, Marshal.SizeOf<Limits>()) ||
           !AssignProcessToJobObject(job, process.SafeHandle))
        {
            int code = Marshal.GetLastWin32Error();
            job.Dispose();
            throw new IOException($"Cannot isolate the profiling worker (Windows error {code}).");
        }
        return job;
    }
}
