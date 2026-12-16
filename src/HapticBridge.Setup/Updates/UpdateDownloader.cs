using System.Net;
using System.Security.Cryptography;

namespace HapticBridge.Setup.Updates;

/// <summary>Downloads a release asset with resume, bounded retries, cancellation and SHA-256 verification.</summary>
public sealed class UpdateDownloader
{
    private const int MaxAttempts = 3;
    private static readonly int[] BackoffMillis = { 1000, 2000, 4000 };
    private static readonly TimeSpan AttemptTimeout = TimeSpan.FromMinutes(5);

    private readonly HttpMessageHandler? _handler;

    public UpdateDownloader() { _handler = null; }
    internal UpdateDownloader(HttpMessageHandler handler) { _handler = handler; }

    private HttpClient CreateClient() =>
        _handler == null ? new HttpClient { Timeout = Timeout.InfiniteTimeSpan } : new HttpClient(_handler, disposeHandler: false);

    /// <summary>Downloads <paramref name="asset"/> to <paramref name="destination"/>, verifying its published digest.</summary>
    public async Task DownloadAsync(UpdateRelease.Asset asset, string destination,
        IProgress<long>? progress = null, CancellationToken cancellationToken = default)
    {
        string expected = asset.Sha256();
        if (expected.Length != 64)
            throw new UpdateCheckException("The release does not publish a usable SHA-256 checksum for this package.");
        if (asset.Size <= 0)
            throw new UpdateCheckException("The release does not publish a package size for this download.");

        string partial = destination + ".part";
        Directory.CreateDirectory(Path.GetDirectoryName(destination)!);
        using CancellationTokenSource attemptTimeout = new CancellationTokenSource();
        for (int attempt = 0; ; attempt++)
        {
            cancellationToken.ThrowIfCancellationRequested();
            try
            {
                await FetchAsync(asset, destination, partial, expected, progress, cancellationToken).ConfigureAwait(false);
                return;
            }
            catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
            {
                throw;
            }
            catch (Exception) when (attempt < MaxAttempts - 1)
            {
                await Task.Delay(BackoffMillis[attempt], cancellationToken).ConfigureAwait(false);
            }
        }
    }

    private async Task FetchAsync(UpdateRelease.Asset asset, string destination, string partial,
        string expected, IProgress<long>? progress, CancellationToken cancellationToken)
    {
        using CancellationTokenSource timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        timeout.CancelAfter(AttemptTimeout);
        long resume = File.Exists(partial) ? new FileInfo(partial).Length : 0;
        if (resume > asset.Size) resume = 0;
        using HttpClient client = CreateClient();
        using HttpRequestMessage request = new HttpRequestMessage(HttpMethod.Get, asset.Url);
        request.Headers.TryAddWithoutValidation("User-Agent", "HapticBridge update");
        if (resume > 0) request.Headers.Range = new System.Net.Http.Headers.RangeHeaderValue(resume, null);
        using HttpResponseMessage response = await client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, timeout.Token).ConfigureAwait(false);
        if (response.StatusCode == HttpStatusCode.NotFound)
            throw new UpdateCheckException("The published package could not be found.");
        response.EnsureSuccessStatusCode();
        bool resumed = resume > 0 && response.StatusCode == HttpStatusCode.PartialContent;
        if (!resumed) resume = 0;
        using Stream body = await response.Content.ReadAsStreamAsync(timeout.Token).ConfigureAwait(false);
        FileStream file = new FileStream(partial, FileMode.OpenOrCreate, FileAccess.Write, FileShare.None, 1 << 16);
        if (!resumed) file.SetLength(0);
        file.Seek(resume, SeekOrigin.Begin);
        byte[] buffer = new byte[1 << 16];
        long received = resume;
        while (true)
        {
            int read = await body.ReadAsync(buffer, timeout.Token).ConfigureAwait(false);
            if (read == 0) break;
            await file.WriteAsync(buffer.AsMemory(0, read), timeout.Token).ConfigureAwait(false);
            received += read;
            progress?.Report(received);
        }
        file.Flush();
        file.Dispose();
        if (asset.Size > 0 && received != asset.Size)
            throw new UpdateCheckException("The download ended early; retrying resumes from the partial file.");
        string actual = Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(partial))).ToLowerInvariant();
        if (actual != expected)
        {
            File.Delete(partial);
            throw new UpdateCheckException("The downloaded package did not match its published SHA-256 checksum.");
        }
        File.Move(partial, destination, overwrite: true);
    }
}
