using System.Text.Json;
using System.Text.Json.Serialization;

namespace QL.Desktop.Core.Models;

// Contrats de l'API (/api/v1). Les noms JSON sont en snake_case : la conversion est
// faite par ApiClient.JsonOptions (JsonNamingPolicy.SnakeCaseLower).

public sealed record UserInfo(
    Guid Id, string Email, string Role, string? FirstName, string? LastName, string Language,
    bool EmailVerified, bool MfaEnabled, bool MarketingOptIn, List<int> StoreIds)
{
    public string DisplayName => $"{FirstName} {LastName}".Trim();
    public bool IsManager => Role is "manager" or "admin";
    public bool IsStaff => Role is "clerk" or "manager" or "admin";
}

public sealed record TokenResponse(
    string AccessToken, string TokenType, int ExpiresIn, bool MfaRequired, bool MfaSetupRequired,
    string? RefreshToken, UserInfo User);

public sealed record MfaSetupResponse(string Secret, string OtpauthUri);

public sealed record Store(int Id, string Code, string Name, string Address, string Phone);

public sealed record Page<T>(List<T> Items, int Total, [property: JsonPropertyName("page")] int PageNumber, int Size)
{
    public int PageCount => Size == 0 ? 0 : (int)Math.Ceiling(Total / (double)Size);
}

public sealed record Dashboard(int StoreId, int ToPrepare, int Ready, int OverduePickups, int LowStock, int PendingAdjustments);

public sealed record OrderItem(
    int Id, int ProductId, string SkuSnapshot, string ProductNameSnapshot, int Quantity, int UnitPriceCents, bool Prepared);

public sealed record StatusEntry(string? FromStatus, string ToStatus, DateTimeOffset CreatedAt, string? Note);

public sealed record StaffOrder(
    Guid Id, string Number, int StoreId, string Status, int SubtotalCents, int DiscountCents, int GstCents,
    int QstCents, int TotalCents, DateTimeOffset CreatedAt, DateTimeOffset? ReservationExpiresAt,
    DateTimeOffset? ReadyAt, DateTimeOffset? PickedUpAt, List<OrderItem> Items, List<StatusEntry> History,
    string? CustomerLastName, bool Overdue)
{
    public int ItemCount => Items.Sum(i => i.Quantity);
    public bool AllPrepared => Items.Count > 0 && Items.All(i => i.Prepared);
}

public sealed record InventoryRow(
    int ProductId, string Sku, string NameFr, string NameEn, string Brand, int StoreId, int OnHand, int Reserved,
    int Available, int ReorderThreshold, string Status, int PriceCents);

public sealed record Movement(
    int Id, string Type, int Quantity, string? Reason, Guid? ActorId, Guid? OrderId, DateTimeOffset CreatedAt);

public sealed record AdjustResult(string Status, int? RequestId, int? OnHand)
{
    public bool PendingApproval => Status == "pending_approval";
}

public sealed record AdjustmentRequest(
    int Id, int ProductId, int StoreId, int Delta, string Reason, string Status, Guid RequestedBy, DateTimeOffset CreatedAt);

public sealed record ReceiveLine(string? Sku, int? ProductId, int Quantity);

/// <summary>Réponse d'erreur uniforme de l'API : {"detail": "...", "code": "...", ...champs extra}.</summary>
public sealed class ApiErrorBody
{
    public string? Detail { get; set; }
    public string? Code { get; set; }

    [JsonExtensionData]
    public Dictionary<string, JsonElement>? Extra { get; set; }

    public string? ExtraString(string key) =>
        Extra != null && Extra.TryGetValue(key, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
}
