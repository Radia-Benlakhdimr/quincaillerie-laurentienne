using System.Net;
using System.Text;
using System.Text.Json;
using QL.Desktop.Core.Models;
using QL.Desktop.Core.Services;

namespace QL.Desktop.Core.Tests;

/// <summary>Faux serveur HTTP : associe "MÉTHODE chemin" à une réponse JSON.</summary>
public sealed class FakeHandler : HttpMessageHandler
{
    public readonly List<(string Method, string Path, string? Body, string? Auth)> Calls = [];
    private readonly Dictionary<string, Queue<(HttpStatusCode, object)>> _routes = new();
    public bool Offline { get; set; }

    public FakeHandler On(string method, string pathPrefix, object body, HttpStatusCode status = HttpStatusCode.OK)
    {
        var key = $"{method} {pathPrefix}";
        if (!_routes.TryGetValue(key, out var q)) _routes[key] = q = new Queue<(HttpStatusCode, object)>();
        q.Enqueue((status, body));
        return this;
    }

    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
    {
        if (Offline) throw new HttpRequestException("connexion refusée");
        var path = request.RequestUri!.PathAndQuery.Replace("/api/v1/", "");
        var body = request.Content is null ? null : await request.Content.ReadAsStringAsync(ct);
        Calls.Add((request.Method.Method, path, body, request.Headers.Authorization?.Parameter));
        var match = _routes.Keys
            .Where(k => k.StartsWith(request.Method.Method + " ") && path.StartsWith(k[(request.Method.Method.Length + 1)..]))
            .OrderByDescending(k => k.Length).FirstOrDefault()
            ?? throw new InvalidOperationException($"Route non simulée : {request.Method} {path}");
        var queue = _routes[match];
        var (status, payload) = queue.Count > 1 ? queue.Dequeue() : queue.Peek();
        var json = payload as string ?? JsonSerializer.Serialize(payload, ApiClient.JsonOptions);
        return new HttpResponseMessage(status) { Content = new StringContent(json, Encoding.UTF8, "application/json") };
    }
}

public static class Data
{
    public static UserInfo Clerk(params int[] stores) =>
        new(Guid.NewGuid(), "commis@ql.test", "clerk", "Léa", "Roy", "fr", true, true, false, stores.ToList());

    public static UserInfo Manager(params int[] stores) =>
        new(Guid.NewGuid(), "gerant@ql.test", "manager", "Marc", "Dion", "fr", true, true, false, stores.ToList());

    public static TokenResponse Tokens(UserInfo user, bool setup = false, string access = "acc-1", string refresh = "ref-1") =>
        new(access, "bearer", 900, user.Role != "client", setup, refresh, user);

    public static readonly Store S1 = new(1, "SJ", "Saint-Jérôme", "455, rue Labelle", "450 555-0101");
    public static readonly Store S2 = new(2, "MT", "Mont-Tremblant", "905, rue de Saint-Jovite", "819 555-0103");

    public static StaffOrder Order(string status = "paid", bool prepared = false, string number = "QL-26-001001") =>
        new(Guid.NewGuid(), number, 1, status, 1000, 0, 50, 100, 1150, DateTimeOffset.Now, null, null, null,
            [new OrderItem(10, 5, "PER-1001", "Perceuse 20 V", 1, 19999, prepared),
             new OrderItem(11, 6, "VIS-1100", "Vis Robertson", 3, 899, prepared)],
            [], "Gagnon", false);

    public static object Page<T>(params T[] items) => new { items, total = items.Length, page = 1, size = 50 };

    public static object Error(string code, string detail = "x", object? extra = null)
    {
        var d = new Dictionary<string, object?> { ["detail"] = detail, ["code"] = code };
        if (extra != null)
            foreach (var p in extra.GetType().GetProperties()) d[p.Name] = p.GetValue(extra);
        return d;
    }
}

public sealed class FakeDialogs : IDialogService
{
    public bool ConfirmResult { get; set; } = true;
    public string? PromptResult { get; set; } = "Non récupérée";
    public List<string> Confirmations { get; } = [];

    public Task<bool> ConfirmAsync(string message)
    {
        Confirmations.Add(message);
        return Task.FromResult(ConfirmResult);
    }

    public Task<string?> PromptAsync(string message, string? initial = null) => Task.FromResult(PromptResult);
}

public sealed class FakeFiles : IFileSaveService
{
    public byte[]? Saved { get; private set; }
    public string? Name { get; private set; }

    public Task<string?> SaveAsync(string suggestedName, byte[] content, string filter)
    {
        Saved = content;
        Name = suggestedName;
        return Task.FromResult<string?>("C:\\temp\\" + suggestedName);
    }
}

public sealed class FakePrinter : IPrintService
{
    public PickingSlip? Printed { get; private set; }
    public void PrintPickingSlip(PickingSlip slip) => Printed = slip;
}

public sealed class FakeScanner(string? result = null, bool available = true) : IQrScanner
{
    public bool IsAvailable => available;
    public Task<string?> ScanAsync(CancellationToken ct = default) => Task.FromResult(result);
}

public sealed class Harness
{
    public FakeHandler Http { get; } = new();
    public Session Session { get; } = new();
    public ApiClient Client { get; }
    public StaffApi Api { get; }

    public Harness()
    {
        Client = ApiClient.Create(new AppSettings { ApiBaseUrl = "http://test" }, Session, Http);
        Api = new StaffApi(Client);
        Localizer.Instance.SetLanguage("fr");
    }

    public Harness SignedIn(UserInfo user, Store store)
    {
        Session.Start(Data.Tokens(user), mfaCompleted: true);
        Session.CurrentStore = store;
        return this;
    }
}
