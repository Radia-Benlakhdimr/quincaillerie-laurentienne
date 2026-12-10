using QL.Desktop.Core.Models;

namespace QL.Desktop.Core.Services;

/// <summary>Appels d'API utilisés par l'application du personnel (routes /auth, /stores, /staff).</summary>
public interface IStaffApi
{
    Task<TokenResponse> LoginAsync(string email, string password, CancellationToken ct = default);
    Task<MfaSetupResponse> SetupMfaAsync(CancellationToken ct = default);
    Task<TokenResponse> VerifyMfaAsync(string code, CancellationToken ct = default);
    Task LogoutAsync(string? refreshToken, CancellationToken ct = default);
    Task<List<Store>> GetStoresAsync(CancellationToken ct = default);
    Task<Dashboard> GetDashboardAsync(int storeId, CancellationToken ct = default);
    Task<Page<StaffOrder>> GetOrdersAsync(int storeId, string? status, string? query, int page = 1, CancellationToken ct = default);
    Task<StaffOrder> GetOrderAsync(Guid orderId, CancellationToken ct = default);
    Task<StaffOrder> SetItemPreparedAsync(Guid orderId, int itemId, bool prepared, CancellationToken ct = default);
    Task<StaffOrder> MarkReadyAsync(Guid orderId, CancellationToken ct = default);
    Task<StaffOrder> CancelOrderAsync(Guid orderId, string reason, CancellationToken ct = default);
    Task<StaffOrder> ValidatePickupByTokenAsync(int storeId, string token, CancellationToken ct = default);
    Task<StaffOrder> ValidatePickupManualAsync(int storeId, string orderNumber, string lastName, CancellationToken ct = default);
    Task<Page<InventoryRow>> GetInventoryAsync(int storeId, string? query, bool lowStockOnly, int page = 1, CancellationToken ct = default);
    Task<Page<Movement>> GetMovementsAsync(int storeId, int productId, CancellationToken ct = default);
    Task<AdjustResult> AdjustAsync(int storeId, int productId, int delta, string reason, CancellationToken ct = default);
    Task<int> ReceiveAsync(int storeId, string reference, IEnumerable<ReceiveLine> lines, CancellationToken ct = default);
    Task<List<AdjustmentRequest>> GetPendingAdjustmentsAsync(int storeId, CancellationToken ct = default);
    Task<AdjustResult> DecideAdjustmentAsync(int requestId, bool approve, CancellationToken ct = default);
    Task<byte[]> DownloadLowStockCsvAsync(int storeId, CancellationToken ct = default);
}

public sealed class StaffApi(ApiClient api) : IStaffApi
{
    private static string Q(string? s) => Uri.EscapeDataString(s ?? "");

    public Task<TokenResponse> LoginAsync(string email, string password, CancellationToken ct = default) =>
        api.PostAsync<TokenResponse>("auth/login", new { email, password }, ct);

    public Task<MfaSetupResponse> SetupMfaAsync(CancellationToken ct = default) =>
        api.PostAsync<MfaSetupResponse>("auth/mfa/setup", null, ct);

    public Task<TokenResponse> VerifyMfaAsync(string code, CancellationToken ct = default) =>
        api.PostAsync<TokenResponse>("auth/mfa/verify", new { code }, ct);

    public async Task LogoutAsync(string? refreshToken, CancellationToken ct = default)
    {
        try
        {
            await api.PostAsync<object>("auth/logout", new { refresh_token = refreshToken }, ct);
        }
        catch (Exception ex) when (ex is ApiException or ApiUnavailableException)
        {
            // La session locale est effacée de toute façon.
        }
    }

    public Task<List<Store>> GetStoresAsync(CancellationToken ct = default) => api.GetAsync<List<Store>>("stores", ct);

    public Task<Dashboard> GetDashboardAsync(int storeId, CancellationToken ct = default) =>
        api.GetAsync<Dashboard>($"staff/dashboard?store_id={storeId}", ct);

    public Task<Page<StaffOrder>> GetOrdersAsync(int storeId, string? status, string? query, int page = 1, CancellationToken ct = default)
    {
        var url = $"staff/orders?store={storeId}&page={page}&size=50";
        if (!string.IsNullOrWhiteSpace(status)) url += $"&status={Q(status)}";
        if (!string.IsNullOrWhiteSpace(query)) url += $"&q={Q(query)}";
        return api.GetAsync<Page<StaffOrder>>(url, ct);
    }

    public Task<StaffOrder> GetOrderAsync(Guid orderId, CancellationToken ct = default) =>
        api.GetAsync<StaffOrder>($"staff/orders/{orderId}", ct);

    public Task<StaffOrder> SetItemPreparedAsync(Guid orderId, int itemId, bool prepared, CancellationToken ct = default) =>
        api.PostAsync<StaffOrder>($"staff/orders/{orderId}/items/{itemId}/prepared", new { prepared }, ct);

    public Task<StaffOrder> MarkReadyAsync(Guid orderId, CancellationToken ct = default) =>
        api.PostAsync<StaffOrder>($"staff/orders/{orderId}/ready", null, ct);

    public Task<StaffOrder> CancelOrderAsync(Guid orderId, string reason, CancellationToken ct = default) =>
        api.PostAsync<StaffOrder>($"staff/orders/{orderId}/cancel", new { reason }, ct);

    public Task<StaffOrder> ValidatePickupByTokenAsync(int storeId, string token, CancellationToken ct = default) =>
        api.PostAsync<StaffOrder>("staff/pickups/validate", new { store_id = storeId, token }, ct);

    public Task<StaffOrder> ValidatePickupManualAsync(int storeId, string orderNumber, string lastName, CancellationToken ct = default) =>
        api.PostAsync<StaffOrder>("staff/pickups/validate",
            new { store_id = storeId, order_number = orderNumber, last_name = lastName }, ct);

    public Task<Page<InventoryRow>> GetInventoryAsync(int storeId, string? query, bool lowStockOnly, int page = 1, CancellationToken ct = default)
    {
        var url = $"staff/inventory?store_id={storeId}&page={page}&size=50&low_stock={(lowStockOnly ? "true" : "false")}";
        if (!string.IsNullOrWhiteSpace(query)) url += $"&q={Q(query)}";
        return api.GetAsync<Page<InventoryRow>>(url, ct);
    }

    public Task<Page<Movement>> GetMovementsAsync(int storeId, int productId, CancellationToken ct = default) =>
        api.GetAsync<Page<Movement>>($"staff/inventory/{productId}/movements?store_id={storeId}", ct);

    public Task<AdjustResult> AdjustAsync(int storeId, int productId, int delta, string reason, CancellationToken ct = default) =>
        api.PostAsync<AdjustResult>("staff/inventory/adjust",
            new { store_id = storeId, product_id = productId, delta, reason }, ct);

    public async Task<int> ReceiveAsync(int storeId, string reference, IEnumerable<ReceiveLine> lines, CancellationToken ct = default)
    {
        var body = new
        {
            store_id = storeId,
            reference,
            lines = lines.Select(l => new { sku = l.Sku, product_id = l.ProductId, quantity = l.Quantity }).ToList(),
        };
        var result = await api.PostAsync<Dictionary<string, int>>("staff/inventory/receive", body, ct);
        return result.TryGetValue("received_lines", out var n) ? n : 0;
    }

    public Task<List<AdjustmentRequest>> GetPendingAdjustmentsAsync(int storeId, CancellationToken ct = default) =>
        api.GetAsync<List<AdjustmentRequest>>($"staff/inventory/adjustments?store_id={storeId}", ct);

    public Task<AdjustResult> DecideAdjustmentAsync(int requestId, bool approve, CancellationToken ct = default) =>
        api.PostAsync<AdjustResult>($"staff/inventory/adjustments/{requestId}/{(approve ? "approve" : "reject")}", null, ct);

    public Task<byte[]> DownloadLowStockCsvAsync(int storeId, CancellationToken ct = default) =>
        api.GetBytesAsync($"staff/inventory/low-stock.csv?store_id={storeId}", ct);
}
