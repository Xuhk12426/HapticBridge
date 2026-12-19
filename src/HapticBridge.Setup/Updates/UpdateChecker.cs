namespace HapticBridge.Setup.Updates;

/// <summary>Fetches the public GitHub release feed for HapticBridge without credentials.</summary>
public sealed class UpdateChecker
{
    public const string Feed = "https://api.github.com/repos/Xuhk12426/HapticBridge/releases?per_page=30";

    private static readonly HttpClient Shared = CreateClient();
    private readonly HttpMessageHandler? _handler;

    public UpdateChecker() { _handler = null; }
    internal UpdateChecker(HttpMessageHandler handler) { _handler = handler; }

    private HttpClient Client => _handler == null ? Shared : new HttpClient(_handler, disposeHandler: false);

    private static HttpClient CreateClient()
    {
        HttpClient client = new HttpClient();
        client.Timeout = TimeSpan.FromSeconds(30);
        return client;
    }

    public async Task<List<UpdateRelease>> CheckAsync(string userAgent, CancellationToken cancellationToken = default)
    {
        using HttpRequestMessage request = new HttpRequestMessage(HttpMethod.Get, Feed);
        request.Headers.TryAddWithoutValidation("User-Agent", userAgent);
        request.Headers.TryAddWithoutValidation("Accept", "application/vnd.github+json");
        HttpResponseMessage response;
        try
        {
            response = await Client.SendAsync(request, cancellationToken).ConfigureAwait(false);
        }
        catch (OperationCanceledException) when (!cancellationToken.IsCancellationRequested)
        {
            throw new UpdateCheckException("The update server could not be reached. Check the network connection.");
        }
        catch (HttpRequestException)
        {
            throw new UpdateCheckException("The update server could not be reached. Check the network connection.");
        }
        using (response)
        {
            int status = (int)response.StatusCode;
            if (status == 403 || status == 429)
                throw new UpdateCheckException("GitHub is rate-limiting update checks from this network. Try again later.");
            if (status == 404)
                throw new UpdateCheckException("The HapticBridge update feed was not found.");
            if (status < 200 || status >= 300)
                throw new UpdateCheckException("GitHub returned HTTP " + status + " for the update feed.");
            string body = await response.Content.ReadAsStringAsync().ConfigureAwait(false);
            return UpdateJson.Releases(body);
        }
    }
}
