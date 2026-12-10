using QL.Desktop.Core.Models;

namespace QL.Desktop.Core.Services;

/// <summary>
/// Session de l'employé : jetons EN MÉMOIRE SEULEMENT (jamais écrits sur le disque).
/// Fermer l'application = se déconnecter. Voir ADR-0004 (stockage des jetons).
/// </summary>
public sealed class Session
{
    public string? AccessToken { get; private set; }
    public string? RefreshToken { get; private set; }
    public UserInfo? User { get; private set; }
    public bool MfaCompleted { get; private set; }
    public Store? CurrentStore { get; set; }
    public List<Store> Stores { get; } = [];

    /// <summary>Déclenché quand la session expire ou est révoquée côté serveur.</summary>
    public event EventHandler? Expired;

    public bool IsAuthenticated => AccessToken is not null && User is not null;

    public void Start(TokenResponse tokens, bool mfaCompleted)
    {
        AccessToken = tokens.AccessToken;
        RefreshToken = tokens.RefreshToken;
        User = tokens.User;
        MfaCompleted = mfaCompleted;
    }

    public void UpdateTokens(string access, string? refresh)
    {
        AccessToken = access;
        RefreshToken = refresh;
    }

    public void Clear()
    {
        AccessToken = null;
        RefreshToken = null;
        User = null;
        MfaCompleted = false;
        CurrentStore = null;
        Stores.Clear();
    }

    public void Expire()
    {
        var wasAuthenticated = IsAuthenticated;
        Clear();
        if (wasAuthenticated) Expired?.Invoke(this, EventArgs.Empty);
    }
}
