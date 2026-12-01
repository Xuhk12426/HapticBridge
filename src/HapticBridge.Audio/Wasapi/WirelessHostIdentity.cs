using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;

namespace HapticBridge.Audio.Wasapi;

internal static class WirelessHostIdentity
{
    private const string Label = "HapticBridge Wireless Host";
    private static readonly object Gate = new();

    internal static (X509Certificate2 Certificate, byte[] Token) Open()
    {
        lock (Gate)
        {
            using var store = new X509Store(StoreName.My, StoreLocation.CurrentUser);
            store.Open(OpenFlags.ReadWrite);
            var valid = store.Certificates.Cast<X509Certificate2>().FirstOrDefault(cert => cert.FriendlyName == Label &&
                cert.Subject == "CN=HapticBridge" && cert.HasPrivateKey && cert.NotAfter > DateTime.Now);
            var certificate = valid ?? Create();
            if (valid is null) store.Add(certificate);
            try
            {
                string folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "HapticBridge", "Wireless");
                Directory.CreateDirectory(folder);
                string path = Path.Combine(folder, certificate.Thumbprint + ".token");
                if (File.Exists(path))
                {
                    using var key = certificate.GetRSAPrivateKey() ?? throw new CryptographicException("Missing host key.");
                    byte[] token = key.Decrypt(File.ReadAllBytes(path), RSAEncryptionPadding.OaepSHA256);
                    if (token.Length != 32) throw new CryptographicException("Invalid saved host token.");
                    return (certificate, token);
                }
                byte[] secret = RandomNumberGenerator.GetBytes(32);
                using var publicKey = certificate.GetRSAPublicKey() ?? throw new CryptographicException("Missing host key.");
                string temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
                try
                {
                    File.WriteAllBytes(temporary, publicKey.Encrypt(secret, RSAEncryptionPadding.OaepSHA256));
                    File.Move(temporary, path);
                }
                finally { if (File.Exists(temporary)) File.Delete(temporary); }
                return (certificate, secret);
            }
            catch
            {
                certificate.Dispose();
                throw;
            }
        }
    }

    private static X509Certificate2 Create()
    {
        using var key = RSA.Create(2048);
        var request = new CertificateRequest("CN=HapticBridge", key, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
        using var selfSigned = request.CreateSelfSigned(DateTimeOffset.UtcNow.AddMinutes(-5), DateTimeOffset.UtcNow.AddYears(3));
        byte[] pfx = selfSigned.Export(X509ContentType.Pkcs12);
        try
        {
            var persisted = X509CertificateLoader.LoadPkcs12(pfx, null,
                X509KeyStorageFlags.UserKeySet | X509KeyStorageFlags.PersistKeySet);
            persisted.FriendlyName = Label;
            return persisted;
        }
        finally { CryptographicOperations.ZeroMemory(pfx); }
    }
}
