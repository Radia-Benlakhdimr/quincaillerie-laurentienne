using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Unicode;
using QL.Desktop.Core.Models;

namespace QL.Desktop.Core.Services;

/// <summary>Erreur renvoyée par l'API (4xx/5xx) avec son code machine (ex. "pickup_wrong_store").</summary>
public sealed class ApiException(HttpStatusCode status, string code, string message, ApiErrorBody? body = null)
    : Exception(message)
{
    public HttpStatusCode Status { get; } = status;
    public string Code { get; } = code;
    public ApiErrorBody? Body { get; } = body;
}

/// <summary>L'API ne répond pas (réseau coupé, serveur arrêté, délai dépassé).</summary>
public sealed class ApiUnavailableException(string message, Exception? inner = null) : Exception(message, inner);

/// <summary>
/// Client HTTP de l'API REST. Points importants (A.8.3) :
/// - jetons conservés EN MÉMOIRE seulement (classe Session) — rien sur le disque;
/// - en-tête X-Client-Type: desktop pour recevoir le jeton de rafraîchissement dans le corps;
/// - un 401 « token_expired » déclenche UN rafraîchissement automatique puis réessaie;
/// - toutes les méthodes sont asynchrones : l'interface ne gèle jamais.
/// </summary>
public sealed class ApiClient
{
    public static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web)
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        PropertyNameCaseInsensitive = true,
        // Accents envoyés tels quels (UTF-8) plutôt qu'en \u00E9 : journaux et débogage plus lisibles.
        Encoder = JavaScriptEncoder.Create(UnicodeRanges.All),
    };

    private readonly HttpClient _http;
    private readonly Session _session;
    private readonly SemaphoreSlim _refreshLock = new(1, 1);

    public event EventHandler<bool>? ConnectivityChanged;
    public bool IsOnline { get; private set; } = true;

    public ApiClient(HttpClient http, Session session)
    {
        _http = http;
        _session = session;
        _http.DefaultRequestHeaders.Remove("X-Client-Type");
        _http.DefaultRequestHeaders.Add("X-Client-Type", "desktop");
    }

    public static ApiClient Create(AppSettings settings, Session session, HttpMessageHandler? handler = null)
    {
        var http = handler is null ? new HttpClient() : new HttpClient(handler);
        http.BaseAddress = new Uri(settings.ApiBaseUrl + "/api/v1/");
        http.Timeout = TimeSpan.FromSeconds(settings.RequestTimeoutSeconds);
        return new ApiClient(http, session);
    }

    public Task<T> GetAsync<T>(string path, CancellationToken ct = default) =>
        SendAsync<T>(() => new HttpRequestMessage(HttpMethod.Get, path), ct);

    public Task<T> PostAsync<T>(string path, object? body = null, CancellationToken ct = default) =>
        SendAsync<T>(() => new HttpRequestMessage(HttpMethod.Post, path) { Content = Json(body ?? new { }) }, ct);

    public Task<T> PutAsync<T>(string path, object body, CancellationToken ct = default) =>
        SendAsync<T>(() => new HttpRequestMessage(HttpMethod.Put, path) { Content = Json(body) }, ct);

    public async Task<byte[]> GetBytesAsync(string path, CancellationToken ct = default)
    {
        using var response = await SendRawAsync(() => new HttpRequestMessage(HttpMethod.Get, path), ct, allowRefresh: true);
        return await response.Content.ReadAsByteArrayAsync(ct);
    }

    private static JsonContent Json(object body) => JsonContent.Create(body, body.GetType(), options: JsonOptions);

    private async Task<T> SendAsync<T>(Func<HttpRequestMessage> factory, CancellationToken ct)
    {
        using var response = await SendRawAsync(factory, ct, allowRefresh: true);
        var result = await response.Content.ReadFromJsonAsync<T>(JsonOptions, ct);
        return result ?? throw new ApiException(response.StatusCode, "empty_response", "Réponse vide");
    }

    private async Task<HttpResponseMessage> SendRawAsync(Func<HttpRequestMessage> factory, CancellationToken ct, bool allowRefresh)
    {
        HttpResponseMessage response;
        try
        {
            using var request = factory();
            if (_session.AccessToken is { } token)
                request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
            response = await _http.SendAsync(request, ct);
            SetOnline(true);
        }
        catch (HttpRequestException ex)
        {
            SetOnline(false);
            throw new ApiUnavailableException("API inaccessible", ex);
        }
        catch (TaskCanceledException ex) when (!ct.IsCancellationRequested)
        {
            SetOnline(false);
            throw new ApiUnavailableException("Délai dépassé", ex);
        }

        if (response.IsSuccessStatusCode) return response;

        var error = await ReadError(response, ct);
        if (response.StatusCode == HttpStatusCode.Unauthorized && error.Code == "token_expired" && allowRefresh
            && await TryRefreshAsync(ct))
        {
            response.Dispose();
            return await SendRawAsync(factory, ct, allowRefresh: false);
        }
        response.Dispose();
        if (response.StatusCode == HttpStatusCode.Unauthorized && error.Code is "token_invalid" or "refresh_invalid" or "refresh_reused")
            _session.Expire();
        throw new ApiException(response.StatusCode, error.Code ?? "http_" + (int)response.StatusCode,
            error.Detail ?? response.ReasonPhrase ?? "Erreur", error);
    }

    private static async Task<ApiErrorBody> ReadError(HttpResponseMessage response, CancellationToken ct)
    {
        try
        {
            return await response.Content.ReadFromJsonAsync<ApiErrorBody>(JsonOptions, ct) ?? new ApiErrorBody();
        }
        catch (Exception ex) when (ex is JsonException or NotSupportedException)
        {
            return new ApiErrorBody { Detail = response.ReasonPhrase };
        }
    }

    /// <summary>Rafraîchit le jeton d'accès (rotation côté serveur). Un seul rafraîchissement à la fois.</summary>
    public async Task<bool> TryRefreshAsync(CancellationToken ct = default)
    {
        if (_session.RefreshToken is null) return false;
        await _refreshLock.WaitAsync(ct);
        try
        {
            using var req = new HttpRequestMessage(HttpMethod.Post, "auth/refresh")
            {
                Content = Json(new { refresh_token = _session.RefreshToken }),
            };
            using var res = await _http.SendAsync(req, ct);
            if (!res.IsSuccessStatusCode)
            {
                _session.Expire();
                return false;
            }
            var tokens = await res.Content.ReadFromJsonAsync<TokenResponse>(JsonOptions, ct);
            if (tokens is null) return false;
            _session.UpdateTokens(tokens.AccessToken, tokens.RefreshToken ?? _session.RefreshToken);
            return true;
        }
        catch (HttpRequestException)
        {
            SetOnline(false);
            return false;
        }
        finally
        {
            _refreshLock.Release();
        }
    }

    private void SetOnline(bool online)
    {
        if (IsOnline == online) return;
        IsOnline = online;
        ConnectivityChanged?.Invoke(this, online);
    }
}
