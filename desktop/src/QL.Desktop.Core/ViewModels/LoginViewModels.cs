using System.Text.RegularExpressions;
using CommunityToolkit.Mvvm.Input;
using QL.Desktop.Core.Models;
using QL.Desktop.Core.Services;

namespace QL.Desktop.Core.ViewModels;

/// <summary>Connexion du personnel. Le mot de passe n'est jamais conservé après l'appel.</summary>
public sealed partial class LoginViewModel : ViewModelBase
{
    private readonly IStaffApi _api;
    private readonly Session _session;
    private readonly Action<TokenResponse> _onPasswordAccepted;
    private string _email = "";

    public LoginViewModel(IStaffApi api, Session session, AppSettings settings, Action<TokenResponse> onPasswordAccepted)
    {
        _api = api;
        _session = session;
        _onPasswordAccepted = onPasswordAccepted;
        ServerLabel = Loc.Format("login.api_url", settings.ApiBaseUrl);
        LoginCommand = new AsyncRelayCommand<string?>(LoginAsync);
    }

    public string ServerLabel { get; }

    public string Email
    {
        get => _email;
        set => SetProperty(ref _email, value);
    }

    /// <summary>Paramètre = mot de passe lu dans le PasswordBox (non lié par sécurité).</summary>
    public IAsyncRelayCommand<string?> LoginCommand { get; }

    private async Task LoginAsync(string? password)
    {
        if (string.IsNullOrWhiteSpace(Email) || string.IsNullOrEmpty(password))
        {
            Error = Loc["login.required"];
            return;
        }
        await RunAsync(async () =>
        {
            var tokens = await _api.LoginAsync(Email.Trim(), password);
            if (!tokens.User.IsStaff)
            {
                await _api.LogoutAsync(tokens.RefreshToken);
                Error = Loc["login.staff_only"];
                return;
            }
            _session.Start(tokens, mfaCompleted: false);
            _onPasswordAccepted(tokens);
        });
    }
}

/// <summary>Deuxième étape : configuration (première fois) puis vérification du code TOTP (A-AUTH-06).</summary>
public sealed partial class MfaViewModel : ViewModelBase
{
    private static readonly Regex SixDigits = new(@"^\d{6}$", RegexOptions.Compiled);
    private readonly IStaffApi _api;
    private readonly Session _session;
    private readonly Func<Task> _onVerified;
    private string _code = "";
    private string? _secret;
    private string? _otpauthUri;

    public MfaViewModel(IStaffApi api, Session session, bool setupRequired, Func<Task> onVerified)
    {
        _api = api;
        _session = session;
        _onVerified = onVerified;
        SetupRequired = setupRequired;
        VerifyCommand = new AsyncRelayCommand(VerifyAsync);
        LoadSetupCommand = new AsyncRelayCommand(LoadSetupAsync);
    }

    public bool SetupRequired { get; }
    public string Intro => SetupRequired ? Loc["mfa.setup_intro"] : Loc["mfa.verify_intro"];

    public string Code
    {
        get => _code;
        set => SetProperty(ref _code, value);
    }

    public string? Secret
    {
        get => _secret;
        private set => SetProperty(ref _secret, value);
    }

    /// <summary>URI otpauth:// — la vue l'affiche en code QR.</summary>
    public string? OtpauthUri
    {
        get => _otpauthUri;
        private set => SetProperty(ref _otpauthUri, value);
    }

    public IAsyncRelayCommand VerifyCommand { get; }
    public IAsyncRelayCommand LoadSetupCommand { get; }

    public async Task LoadSetupAsync()
    {
        if (!SetupRequired || Secret is not null) return;
        await RunAsync(async () =>
        {
            var setup = await _api.SetupMfaAsync();
            Secret = setup.Secret;
            OtpauthUri = setup.OtpauthUri;
        });
    }

    private async Task VerifyAsync()
    {
        var code = (Code ?? "").Replace(" ", "");
        if (!SixDigits.IsMatch(code))
        {
            Error = Loc["mfa.code_format"];
            return;
        }
        var ok = await RunAsync(async () =>
        {
            var tokens = await _api.VerifyMfaAsync(code);
            _session.Start(tokens, mfaCompleted: true);
        });
        if (ok && _session.MfaCompleted)
        {
            Secret = null; // on n'affiche plus la clé une fois la MFA activée
            await _onVerified();
        }
    }
}
