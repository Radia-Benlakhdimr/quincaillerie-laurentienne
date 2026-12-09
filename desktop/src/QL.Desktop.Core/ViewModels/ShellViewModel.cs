using System.Collections.ObjectModel;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using QL.Desktop.Core.Models;
using QL.Desktop.Core.Services;

namespace QL.Desktop.Core.ViewModels;

public sealed class NavItem(string key, ViewModelBase page) : ObservableObject
{
    public string Key { get; } = key;
    public ViewModelBase Page { get; } = page;
    public string Label => Localizer.Instance[Key];
    public void Refresh() => OnPropertyChanged(nameof(Label));
}

/// <summary>Contrat des écrans qui se rechargent quand on les affiche ou qu'on change de magasin.</summary>
public interface IRefreshable
{
    Task RefreshAsync();
}

/// <summary>
/// Fenêtre principale : connexion → MFA → espace de travail lié au magasin de l'employé.
/// La vue associe chaque ViewModel à sa View par DataTemplate (App.xaml).
/// </summary>
public sealed class ShellViewModel : ViewModelBase
{
    private readonly IStaffApi _api;
    private readonly Session _session;
    private readonly AppSettings _settings;
    private readonly Platform _platform;
    private ViewModelBase? _current;
    private NavItem? _selectedNav;
    private Store? _selectedStore;
    private bool _isOnline = true;

    public sealed record Platform(IDialogService Dialogs, IFileSaveService Files, IPrintService Printer, IQrScanner Scanner);

    public ShellViewModel(IStaffApi api, Session session, AppSettings settings, Platform platform, ApiClient? client = null)
    {
        _api = api;
        _session = session;
        _settings = settings;
        _platform = platform;
        Loc.SetLanguage(settings.Language);
        Loc.PropertyChanged += (_, _) =>
        {
            foreach (var n in Navigation) n.Refresh();
            OnPropertyChanged(nameof(ConnectivityLabel));
        };
        if (client != null)
        {
            client.ConnectivityChanged += (_, online) => IsOnline = online;
        }
        _session.Expired += (_, _) => ShowLogin(Loc["app.session_expired"]);
        LogoutCommand = new AsyncRelayCommand(LogoutAsync);
        ToggleLanguageCommand = new RelayCommand(() => Loc.SetLanguage(Loc.Language == "fr" ? "en" : "fr"));
        ShowLogin();
    }

    public ObservableCollection<NavItem> Navigation { get; } = [];
    public ObservableCollection<Store> Stores { get; } = [];

    public ViewModelBase? Current
    {
        get => _current;
        private set
        {
            if (SetProperty(ref _current, value))
            {
                OnPropertyChanged(nameof(IsAuthenticated));
                if (value is IRefreshable r) _ = r.RefreshAsync();
            }
        }
    }

    public NavItem? SelectedNav
    {
        get => _selectedNav;
        set
        {
            if (SetProperty(ref _selectedNav, value) && value != null) Current = value.Page;
        }
    }

    public Store? SelectedStore
    {
        get => _selectedStore;
        set
        {
            if (SetProperty(ref _selectedStore, value) && value != null)
            {
                _session.CurrentStore = value;
                if (Current is IRefreshable r) _ = r.RefreshAsync();
            }
        }
    }

    public bool IsAuthenticated => _session.IsAuthenticated && _session.MfaCompleted && Navigation.Count > 0;
    public string UserLabel => _session.User?.DisplayName ?? "";

    public bool IsOnline
    {
        get => _isOnline;
        set
        {
            if (SetProperty(ref _isOnline, value)) OnPropertyChanged(nameof(ConnectivityLabel));
        }
    }

    public string ConnectivityLabel => IsOnline ? Loc["app.online"] : Loc["app.offline"];

    public IAsyncRelayCommand LogoutCommand { get; }
    public IRelayCommand ToggleLanguageCommand { get; }

    private void ShowLogin(string? message = null)
    {
        Navigation.Clear();
        Stores.Clear();
        _selectedNav = null;
        _selectedStore = null;
        OnPropertyChanged(nameof(SelectedNav));
        OnPropertyChanged(nameof(SelectedStore));
        var login = new LoginViewModel(_api, _session, _settings, OnPasswordAccepted) { Error = message };
        Current = login;
        OnPropertyChanged(nameof(UserLabel));
    }

    private void OnPasswordAccepted(TokenResponse tokens)
    {
        var mfa = new MfaViewModel(_api, _session, tokens.MfaSetupRequired, OpenWorkspaceAsync);
        Current = mfa;
        _ = mfa.LoadSetupAsync();
    }

    /// <summary>Après la MFA : charge les magasins affectés et construit la navigation selon le rôle.</summary>
    public async Task OpenWorkspaceAsync()
    {
        await RunAsync(async () =>
        {
            var all = await _api.GetStoresAsync();
            var user = _session.User!;
            var mine = user.Role == "admin" ? all : all.Where(s => user.StoreIds.Contains(s.Id)).ToList();
            Stores.Clear();
            foreach (var s in mine) Stores.Add(s);
            _session.Stores.Clear();
            _session.Stores.AddRange(mine);

            Navigation.Clear();
            Navigation.Add(new NavItem("nav.dashboard", new DashboardViewModel(_api, _session)));
            Navigation.Add(new NavItem("nav.preparation", new PreparationViewModel(_api, _session, _platform.Dialogs, _platform.Printer)));
            Navigation.Add(new NavItem("nav.pickup", new PickupViewModel(_api, _session, _platform.Scanner)));
            Navigation.Add(new NavItem("nav.inventory", new InventoryViewModel(_api, _session, _platform.Files)));
            if (user.IsManager)
            {
                Navigation.Add(new NavItem("nav.reception", new ReceptionViewModel(_api, _session)));
                Navigation.Add(new NavItem("nav.approvals", new ApprovalsViewModel(_api, _session)));
            }
            _selectedStore = Stores.FirstOrDefault();
            _session.CurrentStore = _selectedStore;
            OnPropertyChanged(nameof(SelectedStore));
            OnPropertyChanged(nameof(UserLabel));
            SelectedNav = Navigation[0];
        });
        OnPropertyChanged(nameof(IsAuthenticated));
    }

    private async Task LogoutAsync()
    {
        await _api.LogoutAsync(_session.RefreshToken);
        _session.Clear();
        ShowLogin();
    }
}
