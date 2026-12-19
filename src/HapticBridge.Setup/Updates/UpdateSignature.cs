using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;

namespace HapticBridge.Setup.Updates;

/// <summary>Verifies the embedded Authenticode signature and the established release identity.</summary>
public static class UpdateSignature
{
    public const string TrustedThumbprint = "CED531310B694CF7EA64FDFBEC8A562B2F010C92";
    public static readonly string[] RequiredBinaries =
    {
        "HapticBridge.exe", "HapticBridge.dll", "HapticBridge.Core.dll",
        "HapticBridge.Audio.dll", "HapticBridge.Integrations.dll", "HapticBridge.Setup.dll"
    };

    private static readonly Guid VerifyAction = new("00AAC56B-CD44-11D0-8CC2-00C04FC295EE");
    private const int UntrustedRoot = unchecked((int)0x800B0109);

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct FileInfo
    {
        public uint Size;
        [MarshalAs(UnmanagedType.LPWStr)] public string Path;
        public IntPtr Handle, KnownSubject;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct TrustData
    {
        public uint Size;
        public IntPtr Policy, Sip;
        public uint Ui, Revocation, Choice;
        public IntPtr File;
        public uint StateAction;
        public IntPtr State, Url;
        public uint Flags, UiContext;
        public IntPtr SignatureSettings;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct ProviderCertificate
    {
        public uint Size;
        public IntPtr Certificate;
    }

    [DllImport("wintrust.dll", ExactSpelling = true)]
    private static extern int WinVerifyTrust(IntPtr window, ref Guid action, ref TrustData data);
    [DllImport("wintrust.dll", ExactSpelling = true)]
    private static extern IntPtr WTHelperProvDataFromStateData(IntPtr state);
    [DllImport("wintrust.dll", ExactSpelling = true)]
    private static extern IntPtr WTHelperGetProvSignerFromChain(IntPtr data, uint signer, [MarshalAs(UnmanagedType.Bool)] bool counterSigner, uint counterSignerIndex);
    [DllImport("wintrust.dll", ExactSpelling = true)]
    private static extern IntPtr WTHelperGetProvCertFromChain(IntPtr signer, uint index);

    public static bool IsTrusted(string path)
    {
        try
        {
            using X509Certificate2? certificate = Verify(path);
            return certificate != null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or CryptographicException
            or ArgumentException or DllNotFoundException or EntryPointNotFoundException or ExternalException)
        {
            return false;
        }
    }

    // The release identity is self-signed. Windows may report an untrusted root for it.
    // Accept that result only after checking the actual verified signer against our pin
    // and validating its code-signing chain with that exact certificate as the root.
    internal static X509Certificate2? Verify(string path)
    {
        if (!OperatingSystem.IsWindows()) return null;
        using FileStream file = new(path, FileMode.Open, FileAccess.Read, FileShare.Read);
        FileInfo info = new() { Size = (uint)Marshal.SizeOf<FileInfo>(), Path = Path.GetFullPath(path),
            Handle = file.SafeFileHandle.DangerousGetHandle() };
        IntPtr pointer = Marshal.AllocHGlobal(Marshal.SizeOf<FileInfo>());
        TrustData data = default;
        bool initialized = false;
        try
        {
            Marshal.StructureToPtr(info, pointer, false);
            initialized = true;
            data = new TrustData { Size = (uint)Marshal.SizeOf<TrustData>(), Ui = 2, Choice = 1,
                File = pointer, StateAction = 1, Flags = 0x1000 | 0x10 };
            Guid action = VerifyAction;
            int status = WinVerifyTrust(IntPtr.Zero, ref action, ref data);
            if (status != 0 && status != UntrustedRoot) return null;
            IntPtr provider = WTHelperProvDataFromStateData(data.State);
            if (provider == IntPtr.Zero) return null;
            IntPtr signer = WTHelperGetProvSignerFromChain(provider, 0, false, 0);
            if (signer == IntPtr.Zero) return null;
            IntPtr certPtr = WTHelperGetProvCertFromChain(signer, 0);
            if (certPtr == IntPtr.Zero) return null;
            IntPtr context = Marshal.PtrToStructure<ProviderCertificate>(certPtr).Certificate;
            if (context == IntPtr.Zero) return null;
#pragma warning disable SYSLIB0057 // Copy the certificate context while the trust state is alive.
            X509Certificate2 certificate = new(context);
#pragma warning restore SYSLIB0057
            if (!string.Equals(certificate.Thumbprint, TrustedThumbprint, StringComparison.OrdinalIgnoreCase)
                || !certificate.SubjectName.RawData.SequenceEqual(certificate.IssuerName.RawData))
            {
                certificate.Dispose();
                return null;
            }
            using X509Chain chain = new();
            chain.ChainPolicy.TrustMode = X509ChainTrustMode.CustomRootTrust;
            chain.ChainPolicy.CustomTrustStore.Add(certificate);
            chain.ChainPolicy.RevocationMode = X509RevocationMode.NoCheck;
            chain.ChainPolicy.ApplicationPolicy.Add(new Oid("1.3.6.1.5.5.7.3.3"));
            if (!chain.Build(certificate))
            {
                certificate.Dispose();
                return null;
            }
            return certificate;
        }
        finally
        {
            if (data.State != IntPtr.Zero)
            {
                data.StateAction = 2;
                Guid action = VerifyAction;
                WinVerifyTrust(IntPtr.Zero, ref action, ref data);
            }
            if (initialized) Marshal.DestroyStructure<FileInfo>(pointer);
            Marshal.FreeHGlobal(pointer);
        }
    }

    public static (bool Ok, string Reason) VerifyPackage(string stagingDir)
    {
        try
        {
            foreach (string name in RequiredBinaries)
                if (!File.Exists(Path.Combine(stagingDir, name))) return (false, "The package is missing " + name + ".");
            using X509Certificate2? publisher = Verify(Path.Combine(stagingDir, RequiredBinaries[0]));
            if (publisher == null) return (false, "HapticBridge.exe has an invalid or unexpected signature.");
            foreach (string name in RequiredBinaries.Skip(1))
                if (!IsTrusted(Path.Combine(stagingDir, name))) return (false, name + " has an invalid or unexpected signature.");
            return UpdatePackageManifest.Verify(stagingDir, publisher);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or CryptographicException
            or ArgumentException or System.Text.Json.JsonException or ExternalException)
        {
            return (false, "The package could not be verified.");
        }
    }
}
