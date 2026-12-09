using System.Collections.ObjectModel;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using QL.Desktop.Core.Models;
using QL.Desktop.Core.Services;

namespace QL.Desktop.Core.ViewModels;

// ---------------------------------------------------------------- Tableau de bord
public sealed class DashboardViewModel(IStaffApi api, Session session) : ViewModelBase, IRefreshable
{
    private Dashboard? _data;

    public Dashboard? Data
    {
        get => _data;
        private set => SetProperty(ref _data, value);
    }

    public string Welcome => Loc.Format("dash.welcome", session.User?.FirstName ?? "");

    public async Task RefreshAsync()
    {
        if (session.CurrentStore is not { } store) return;
        await RunAsync(async () => Data = await api.GetDashboardAsync(store.Id));
    }
}

// ---------------------------------------------------------------- Préparation (A-INV-05)
public sealed class PreparationViewModel : ViewModelBase, IRefreshable
{
    private readonly IStaffApi _api;
    private readonly Session _session;
    private readonly IDialogService _dialogs;
    private readonly IPrintService _printer;
    private StaffOrder? _selected;
    private string _filter = "to_prepare";
    private string _search = "";

    public PreparationViewModel(IStaffApi api, Session session, IDialogService dialogs, IPrintService printer)
    {
        _api = api;
        _session = session;
        _dialogs = dialogs;
        _printer = printer;
        RefreshCommand = new AsyncRelayCommand(RefreshAsync);
        ToggleItemCommand = new AsyncRelayCommand<OrderItem?>(ToggleItemAsync);
        MarkReadyCommand = new AsyncRelayCommand(MarkReadyAsync, () => Selected is { Status: "paid" or "preparing" });
        PrintCommand = new RelayCommand(Print, () => Selected != null);
        CancelCommand = new AsyncRelayCommand(CancelAsync, () => CanCancel);
        SetFilterCommand = new AsyncRelayCommand<string?>(async f => { Filter = f ?? "to_prepare"; await RefreshAsync(); });
    }

    public ObservableCollection<StaffOrder> Orders { get; } = [];
    public IAsyncRelayCommand RefreshCommand { get; }
    public IAsyncRelayCommand<OrderItem?> ToggleItemCommand { get; }
    public IAsyncRelayCommand MarkReadyCommand { get; }
    public IRelayCommand PrintCommand { get; }
    public IAsyncRelayCommand CancelCommand { get; }
    public IAsyncRelayCommand<string?> SetFilterCommand { get; }

    public bool IsManager => _session.User?.IsManager == true;
    public bool CanCancel => IsManager && Selected is { Status: "paid" or "preparing" or "ready_for_pickup" };

    public string Filter
    {
        get => _filter;
        set => SetProperty(ref _filter, value);
    }

    public string Search
    {
        get => _search;
        set => SetProperty(ref _search, value);
    }

    public StaffOrder? Selected
    {
        get => _selected;
        set
        {
            if (SetProperty(ref _selected, value))
            {
                OnPropertyChanged(nameof(CanCancel));
                MarkReadyCommand.NotifyCanExecuteChanged();
                PrintCommand.NotifyCanExecuteChanged();
                CancelCommand.NotifyCanExecuteChanged();
            }
        }
    }

    public async Task RefreshAsync()
    {
        if (_session.CurrentStore is not { } store) return;
        var keep = Selected?.Id;
        await RunAsync(async () =>
        {
            var status = Filter == "ready" ? "ready_for_pickup" : Filter;
            var page = await _api.GetOrdersAsync(store.Id, status, Search);
            Orders.Clear();
            foreach (var o in page.Items) Orders.Add(o);
            Selected = Orders.FirstOrDefault(o => o.Id == keep) ?? Orders.FirstOrDefault();
            if (Orders.Count == 0) Info = Loc["prep.empty"];
        });
    }

    private void Replace(StaffOrder updated)
    {
        var idx = Orders.ToList().FindIndex(o => o.Id == updated.Id);
        if (idx >= 0) Orders[idx] = updated;
        Selected = updated;
    }

    private async Task ToggleItemAsync(OrderItem? item)
    {
        if (Selected is null || item is null) return;
        var order = Selected;
        await RunAsync(async () => Replace(await _api.SetItemPreparedAsync(order.Id, item.Id, !item.Prepared)));
    }

    private async Task MarkReadyAsync()
    {
        if (Selected is not { } order) return;
        if (!order.AllPrepared && !await _dialogs.ConfirmAsync(Loc["prep.not_all_prepared"])) return;
        var ok = await RunAsync(async () =>
        {
            var updated = await _api.MarkReadyAsync(order.Id);
            Orders.Remove(Orders.First(o => o.Id == order.Id));
            Selected = Orders.FirstOrDefault();
            Info = Loc.Format("prep.ready_done", updated.Number);
        });
        if (!ok) await RefreshAfterConflict();
    }

    private async Task CancelAsync()
    {
        if (Selected is not { } order) return;
        if (!await _dialogs.ConfirmAsync(Loc.Format("prep.cancel_confirm", order.Number))) return;
        var reason = await _dialogs.PromptAsync(Loc["prep.cancel_reason"]);
        if (string.IsNullOrWhiteSpace(reason) || reason.Trim().Length < 3)
        {
            Error = Loc["inv.reason_required"];
            return;
        }
        var ok = await RunAsync(async () =>
        {
            var updated = await _api.CancelOrderAsync(order.Id, reason.Trim());
            Orders.Remove(Orders.First(o => o.Id == order.Id));
            Selected = Orders.FirstOrDefault();
            Info = Loc.Format("prep.cancelled_done", updated.Number);
        });
        if (!ok) await RefreshAfterConflict();
    }

    private async Task RefreshAfterConflict()
    {
        var message = Error;
        await RefreshAsync();
        Error = message;
    }

    private void Print()
    {
        if (Selected is null || _session.CurrentStore is null) return;
        _printer.PrintPickingSlip(PickingSlipBuilder.Build(Selected, _session.CurrentStore, Loc, DateTimeOffset.Now));
    }
}

// ---------------------------------------------------------------- Cueillette (A-PCK-02/03)
public sealed class PickupViewModel : ViewModelBase, IRefreshable
{
    private readonly IStaffApi _api;
    private readonly Session _session;
    private readonly IQrScanner _scanner;
    private string _scanText = "";
    private string _orderNumber = "";
    private string _lastName = "";
    private StaffOrder? _lastValidated;

    public PickupViewModel(IStaffApi api, Session session, IQrScanner scanner)
    {
        _api = api;
        _session = session;
        _scanner = scanner;
        ValidateScanCommand = new AsyncRelayCommand(() => ValidateTokenAsync(ScanText));
        ValidateManualCommand = new AsyncRelayCommand(ValidateManualAsync);
        CameraCommand = new AsyncRelayCommand(ScanWithCameraAsync, () => _scanner.IsAvailable);
    }

    public string ScanText
    {
        get => _scanText;
        set => SetProperty(ref _scanText, value);
    }

    public string OrderNumber
    {
        get => _orderNumber;
        set => SetProperty(ref _orderNumber, value);
    }

    public string LastName
    {
        get => _lastName;
        set => SetProperty(ref _lastName, value);
    }

    /// <summary>Dernière commande remise : la vue affiche ses articles pour vérification.</summary>
    public StaffOrder? LastValidated
    {
        get => _lastValidated;
        private set => SetProperty(ref _lastValidated, value);
    }

    public IAsyncRelayCommand ValidateScanCommand { get; }
    public IAsyncRelayCommand ValidateManualCommand { get; }
    public IAsyncRelayCommand CameraCommand { get; }

    public Task RefreshAsync()
    {
        Error = null;
        Info = null;
        return Task.CompletedTask;
    }

    public async Task ValidateTokenAsync(string? token)
    {
        if (_session.CurrentStore is not { } store || string.IsNullOrWhiteSpace(token)) return;
        LastValidated = null;
        await RunAsync(async () =>
        {
            var order = await _api.ValidatePickupByTokenAsync(store.Id, token.Trim());
            LastValidated = order;
            Info = Loc.Format("pickup.success", order.Number);
        });
        ScanText = ""; // prêt pour le prochain client (lecteur USB = clavier)
    }

    private async Task ValidateManualAsync()
    {
        if (_session.CurrentStore is not { } store) return;
        if (string.IsNullOrWhiteSpace(OrderNumber) || string.IsNullOrWhiteSpace(LastName))
        {
            Error = Loc["pickup.manual_required"];
            return;
        }
        LastValidated = null;
        var ok = await RunAsync(async () =>
        {
            var order = await _api.ValidatePickupManualAsync(store.Id, OrderNumber.Trim(), LastName.Trim());
            LastValidated = order;
            Info = Loc.Format("pickup.success", order.Number);
        });
        if (ok)
        {
            OrderNumber = "";
            LastName = "";
        }
    }

    private async Task ScanWithCameraAsync()
    {
        var text = await _scanner.ScanAsync();
        if (!string.IsNullOrWhiteSpace(text)) await ValidateTokenAsync(text);
    }

    /// <summary>Messages précis exigés par l'annexe A (autre magasin, déjà récupérée le … par …).</summary>
    protected override string DescribeError(ApiException ex) => ex.Code switch
    {
        "pickup_wrong_store" => Loc.Format("pickup.wrong_store", ex.Body?.ExtraString("store") ?? "?"),
        "pickup_already_done" => Loc.Format("pickup.already_done",
            DateTimeOffset.TryParse(ex.Body?.ExtraString("picked_up_at"), out var at) ? Loc.Date(at) : "?",
            ex.Body?.ExtraString("by") ?? "?"),
        _ => base.DescribeError(ex),
    };
}

// ---------------------------------------------------------------- Stocks (A-INV-01/03/04)
public sealed class InventoryViewModel : ViewModelBase, IRefreshable
{
    private readonly IStaffApi _api;
    private readonly Session _session;
    private readonly IFileSaveService _files;
    private string _search = "";
    private bool _lowOnly;
    private int _page = 1;
    private int _pageCount = 1;
    private InventoryRow? _selected;
    private string _delta = "";
    private string _reason = "";

    public InventoryViewModel(IStaffApi api, Session session, IFileSaveService files)
    {
        _api = api;
        _session = session;
        _files = files;
        RefreshCommand = new AsyncRelayCommand(async () => { _page = 1; await RefreshAsync(); });
        NextPageCommand = new AsyncRelayCommand(async () => { _page++; await RefreshAsync(); }, () => _page < _pageCount);
        PreviousPageCommand = new AsyncRelayCommand(async () => { _page--; await RefreshAsync(); }, () => _page > 1);
        AdjustCommand = new AsyncRelayCommand(AdjustAsync, () => Selected != null);
        ExportCommand = new AsyncRelayCommand(ExportAsync);
        ExportLowStockCommand = new AsyncRelayCommand(ExportLowStockAsync);
    }

    public ObservableCollection<InventoryRow> Rows { get; } = [];
    public ObservableCollection<Movement> Movements { get; } = [];
    public IReadOnlyList<string> ReasonSuggestions => [Loc["inv.reason.loss"], Loc["inv.reason.damage"], Loc["inv.reason.count"]];

    public IAsyncRelayCommand RefreshCommand { get; }
    public IAsyncRelayCommand NextPageCommand { get; }
    public IAsyncRelayCommand PreviousPageCommand { get; }
    public IAsyncRelayCommand AdjustCommand { get; }
    public IAsyncRelayCommand ExportCommand { get; }
    public IAsyncRelayCommand ExportLowStockCommand { get; }

    public string PageLabel => Loc.Format("app.page", _page, Math.Max(1, _pageCount));

    public string Search
    {
        get => _search;
        set => SetProperty(ref _search, value);
    }

    public bool LowOnly
    {
        get => _lowOnly;
        set
        {
            if (SetProperty(ref _lowOnly, value)) _ = RefreshCommand.ExecuteAsync(null);
        }
    }

    public InventoryRow? Selected
    {
        get => _selected;
        set
        {
            if (SetProperty(ref _selected, value))
            {
                AdjustCommand.NotifyCanExecuteChanged();
                _ = LoadMovementsAsync();
            }
        }
    }

    public string Delta
    {
        get => _delta;
        set => SetProperty(ref _delta, value);
    }

    public string Reason
    {
        get => _reason;
        set => SetProperty(ref _reason, value);
    }

    public async Task RefreshAsync()
    {
        if (_session.CurrentStore is not { } store) return;
        await RunAsync(async () =>
        {
            var page = await _api.GetInventoryAsync(store.Id, Search, LowOnly, _page);
            _pageCount = page.PageCount;
            Rows.Clear();
            foreach (var r in page.Items) Rows.Add(r);
            OnPropertyChanged(nameof(PageLabel));
        });
        NextPageCommand.NotifyCanExecuteChanged();
        PreviousPageCommand.NotifyCanExecuteChanged();
    }

    private async Task LoadMovementsAsync()
    {
        Movements.Clear();
        if (Selected is null || _session.CurrentStore is null) return;
        try
        {
            var page = await _api.GetMovementsAsync(_session.CurrentStore.Id, Selected.ProductId);
            foreach (var m in page.Items) Movements.Add(m);
        }
        catch (Exception ex) when (ex is ApiException or ApiUnavailableException)
        {
            // Historique facultatif : l'écran reste utilisable.
        }
    }

    private async Task AdjustAsync()
    {
        if (Selected is not { } row || _session.CurrentStore is not { } store) return;
        if (!int.TryParse(Delta?.Replace("+", ""), out var delta) || delta == 0)
        {
            Error = Loc["inv.delta_invalid"];
            return;
        }
        if (string.IsNullOrWhiteSpace(Reason) || Reason.Trim().Length < 3)
        {
            Error = Loc["inv.reason_required"];
            return;
        }
        AdjustResult? result = null;
        var ok = await RunAsync(async () => result = await _api.AdjustAsync(store.Id, row.ProductId, delta, Reason.Trim()));
        if (!ok || result is null) return;
        var message = result.PendingApproval
            ? Loc.Format("inv.adjust_pending", result.RequestId)
            : Loc.Format("inv.adjust_applied", result.OnHand);
        Delta = "";
        Reason = "";
        await RefreshAsync();
        Info = message;
    }

    private async Task ExportAsync()
    {
        var bytes = CsvExporter.Inventory(Rows, Loc);
        var path = await _files.SaveAsync($"stocks-{_session.CurrentStore?.Code}-{DateTime.Now:yyyyMMdd}.csv", bytes, "CSV|*.csv");
        if (path != null) Info = Loc.Format("inv.exported", path);
    }

    private async Task ExportLowStockAsync()
    {
        if (_session.CurrentStore is not { } store) return;
        byte[]? bytes = null;
        if (!await RunAsync(async () => bytes = await _api.DownloadLowStockCsvAsync(store.Id)) || bytes is null) return;
        var path = await _files.SaveAsync($"stock-faible-{store.Code}-{DateTime.Now:yyyyMMdd}.csv", bytes, "CSV|*.csv");
        if (path != null) Info = Loc.Format("inv.exported", path);
    }
}

// ---------------------------------------------------------------- Réception (A-INV-02, gérant)
public sealed class ReceptionLine : ObservableObject
{
    private string _sku = "";
    private int _quantity = 1;

    public string Sku
    {
        get => _sku;
        set => SetProperty(ref _sku, value);
    }

    public int Quantity
    {
        get => _quantity;
        set => SetProperty(ref _quantity, value);
    }
}

public sealed class ReceptionViewModel : ViewModelBase, IRefreshable
{
    private readonly IStaffApi _api;
    private readonly Session _session;
    private string _reference = "";

    public ReceptionViewModel(IStaffApi api, Session session)
    {
        _api = api;
        _session = session;
        AddLineCommand = new RelayCommand(() => Lines.Add(new ReceptionLine()));
        RemoveLineCommand = new RelayCommand<ReceptionLine?>(l => { if (l != null) Lines.Remove(l); });
        SubmitCommand = new AsyncRelayCommand(SubmitAsync);
        Lines.Add(new ReceptionLine());
    }

    public ObservableCollection<ReceptionLine> Lines { get; } = [];
    public IRelayCommand AddLineCommand { get; }
    public IRelayCommand<ReceptionLine?> RemoveLineCommand { get; }
    public IAsyncRelayCommand SubmitCommand { get; }

    public string Reference
    {
        get => _reference;
        set => SetProperty(ref _reference, value);
    }

    public Task RefreshAsync() => Task.CompletedTask;

    private async Task SubmitAsync()
    {
        if (_session.CurrentStore is not { } store) return;
        if (string.IsNullOrWhiteSpace(Reference))
        {
            Error = Loc["rec.reference_required"];
            return;
        }
        var lines = Lines.Where(l => !string.IsNullOrWhiteSpace(l.Sku)).ToList();
        if (lines.Count == 0 || lines.Any(l => l.Quantity <= 0))
        {
            Error = Loc["rec.invalid"];
            return;
        }
        var count = 0;
        var ok = await RunAsync(async () => count = await _api.ReceiveAsync(store.Id, Reference.Trim(),
            lines.Select(l => new ReceiveLine(l.Sku.Trim().ToUpperInvariant(), null, l.Quantity))));
        if (!ok) return;
        Info = Loc.Format("rec.done", count);
        Reference = "";
        Lines.Clear();
        Lines.Add(new ReceptionLine());
    }
}

// ---------------------------------------------------------------- Approbations (A-INV-03, gérant)
public sealed class ApprovalsViewModel : ViewModelBase, IRefreshable
{
    private readonly IStaffApi _api;
    private readonly Session _session;

    public ApprovalsViewModel(IStaffApi api, Session session)
    {
        _api = api;
        _session = session;
        ApproveCommand = new AsyncRelayCommand<AdjustmentRequest?>(r => DecideAsync(r, true));
        RejectCommand = new AsyncRelayCommand<AdjustmentRequest?>(r => DecideAsync(r, false));
        RefreshCommand = new AsyncRelayCommand(RefreshAsync);
    }

    public ObservableCollection<AdjustmentRequest> Requests { get; } = [];
    public IAsyncRelayCommand<AdjustmentRequest?> ApproveCommand { get; }
    public IAsyncRelayCommand<AdjustmentRequest?> RejectCommand { get; }
    public IAsyncRelayCommand RefreshCommand { get; }

    public async Task RefreshAsync()
    {
        if (_session.CurrentStore is not { } store) return;
        await RunAsync(async () =>
        {
            Requests.Clear();
            foreach (var r in await _api.GetPendingAdjustmentsAsync(store.Id)) Requests.Add(r);
            if (Requests.Count == 0) Info = Loc["appr.empty"];
        });
    }

    private async Task DecideAsync(AdjustmentRequest? request, bool approve)
    {
        if (request is null) return;
        var ok = await RunAsync(async () => await _api.DecideAdjustmentAsync(request.Id, approve));
        if (!ok) return;
        Requests.Remove(request);
        Info = Loc.Format("appr.done", request.Id);
    }
}
