using System.Runtime.InteropServices;
using HapticBridge.Audio.Native;
using HapticBridge.Core.Models;

namespace HapticBridge.Audio.Wasapi;

/// <summary>Shared WASAPI endpoint and capture helpers for native haptic playback.</summary>
internal static class WasapiAudio
{
    internal const uint EventCallback = 0x00040000;
    internal const uint Loopback = 0x00020000;
    private const uint Silent = (uint)WasapiCaptureFlags.Silent;

    internal delegate void ReadCapturePacket(ReadOnlySpan<byte> bytes, HapticPcmPacket packet);

    internal static unsafe void DrainCapture(IAudioCaptureClient capture, int frameBytes, uint capacity,
        byte[] silence, CancellationToken stop, ReadCapturePacket read, Action<HapticPcmPacket>? released = null)
    {
        while (!stop.IsCancellationRequested)
        {
            Check(capture.GetNextPacketSize(out uint available), "query loopback packet");
            if (available == 0) break;
            Check(capture.GetBuffer(out nint data, out uint frames, out uint flags,
                out ulong devicePosition, out ulong qpcTime), "lock loopback packet");
            var packet = new HapticPcmPacket((int)frames, devicePosition, qpcTime, (WasapiCaptureFlags)flags);
            try
            {
                if (frames == 0) break;
                if (frames > capacity || (data == 0 && (flags & Silent) == 0))
                    throw new IOException("WASAPI returned an invalid loopback packet.");
                int bytes = checked((int)frames * frameBytes);
                read((flags & Silent) != 0
                    ? silence.AsSpan(0, bytes)
                    : new ReadOnlySpan<byte>((void*)data, bytes), packet);
            }
            finally { Check(capture.ReleaseBuffer(frames), "release loopback packet"); }
            released?.Invoke(packet);
        }
    }

    internal static bool IsDualSenseEndpoint(AudioEndpointModel source) =>
        source.IsActive && source.EndpointType == AudioEndpointType.VirtualDualSense &&
        !string.IsNullOrWhiteSpace(source.Id);

    internal static void Check(int result, string operation)
    {
        if (result < 0) throw new COMException($"WASAPI could not {operation} (0x{result:X8}).", result);
    }

    internal sealed class AudioClientEndpoint : IDisposable
    {
        private object? _clientObject;
        private nint _format;

        public IAudioClient Client { get; }
        public WasapiMixFormat Format { get; }

        public AudioClientEndpoint(string endpointId)
        {
            ArgumentException.ThrowIfNullOrWhiteSpace(endpointId);
            var enumerator = (IMMDeviceEnumerator)new MMDeviceEnumeratorComObject();
            try
            {
                Check(enumerator.GetDevice(endpointId, out var device), "open the specified endpoint");
                try
                {
                    Check(device.GetState(out int state), "read the endpoint state");
                    if (state != CoreAudioConstants.DEVICE_STATE_ACTIVE) throw new NotSupportedException("The audio endpoint is inactive.");
                    var iid = typeof(IAudioClient).GUID;
                    Check(device.Activate(ref iid, 1, 0, out var native), "activate IAudioClient");
                    _clientObject = native;
                    Client = (IAudioClient)native;
                    Check(Client.GetMixFormat(out _format), "read the endpoint mix format");
                    if (_format == 0) throw new FormatException("WASAPI returned no format descriptor.");
                    int length = unchecked((ushort)Marshal.ReadInt16(_format)) == 0xFFFE &&
                        Marshal.ReadInt16(_format, 16) >= WasapiMixFormat.ExtendedBytes - WasapiMixFormat.HeaderBytes
                        ? WasapiMixFormat.ExtendedBytes : WasapiMixFormat.HeaderBytes;
                    var bytes = new byte[length];
                    Marshal.Copy(_format, bytes, 0, length);
                    Format = WasapiMixFormat.Parse(bytes);
                }
                finally { Marshal.ReleaseComObject(device); }
            }
            catch
            {
                Dispose();
                throw;
            }
            finally { Marshal.ReleaseComObject(enumerator); }
        }

        public void Initialize(uint flags, AutoResetEvent signal, nint streamFormat = 0)
        {
            const int shared = 0;
            Check(Client.Initialize(shared, flags, 0, 0, streamFormat == 0 ? _format : streamFormat, 0), "initialize the shared-mode stream");
            Check(Client.SetEventHandle(signal.SafeWaitHandle.DangerousGetHandle()), "register the stream event");
        }

        public T GetService<T>() where T : class
        {
            var iid = typeof(T).GUID;
            Check(Client.GetService(iid, out var native), "open the stream service");
            if (native is T service) return service;
            Marshal.ReleaseComObject(native);
            throw new NotSupportedException($"The endpoint returned an unexpected {typeof(T).Name} service.");
        }

        public void Dispose()
        {
            if (_format != 0)
            {
                Marshal.FreeCoTaskMem(_format);
                _format = 0;
            }
            if (_clientObject is not null)
            {
                Marshal.ReleaseComObject(_clientObject);
                _clientObject = null;
            }
        }
    }
}
