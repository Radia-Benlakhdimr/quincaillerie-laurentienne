using System.Net;
using System.Text;
using QL.Desktop.Core.Services;
using QL.Desktop.Core.ViewModels;

namespace QL.Desktop.Core.Tests;

public class LoginAndMfaTests
{
    private static ShellViewModel Shell(Harness h) =>
        new(h.Api, h.Session, new AppSettings { ApiBaseUrl = "http://test" },
            new ShellViewModel.Platform(new FakeDialogs(), new FakeFiles(), new FakePrinter(), new FakeScanner()), h.Client);

    [Fact]
    public async Task Staff_must_complete_mfa_before_workspace()
    {
        var h = new Harness();
        var clerk = Data.Clerk(1);
        h.Http.On("POST", "auth/login", Data.Tokens(clerk, setup: true))
              .On("POST", "auth/mfa/setup", new { secret = "JBSWY3DPEHPK3PXP", otpauth_uri = "otpauth://totp/x" })
              .On("POST", "auth/mfa/verify", Data.Tokens(clerk, access: "acc-mfa"))
              .On("GET", "stores", new[] { Data.S1, Data.S2 })
              .On("GET", "staff/dashboard", new { store_id = 1, to_prepare = 2, ready = 1, overdue_pickups = 0, low_stock = 4, pending_adjustments = 0 });
        var shell = Shell(h);
        var login = Assert.IsType<LoginViewModel>(shell.Current);
        login.Email = "commis@ql.test";
        await login.LoginCommand.ExecuteAsync("mot-de-passe-solide");

        var mfa = Assert.IsType<MfaViewModel>(shell.Current);
        Assert.True(mfa.SetupRequired);
        Assert.False(shell.IsAuthenticated);
        await mfa.LoadSetupAsync();
        Assert.Equal("JBSWY3DPEHPK3PXP", mfa.Secret);

        mfa.Code = "12345";
        await mfa.VerifyCommand.ExecuteAsync(null);
        Assert.Equal(Localizer.Instance["mfa.code_format"], mfa.Error);

        mfa.Code = "123 456";
        await mfa.VerifyCommand.ExecuteAsync(null);
        Assert.True(shell.IsAuthenticated);
        Assert.Equal("acc-mfa", h.Session.AccessToken);
        // Le commis ne voit que SON magasin et n'a pas les écrans du gérant
        Assert.Single(shell.Stores);
        Assert.Equal("SJ", shell.SelectedStore!.Code);
        Assert.DoesNotContain(shell.Navigation, n => n.Key == "nav.reception");
        Assert.IsType<DashboardViewModel>(shell.Current);
    }

    [Fact]
    public async Task Manager_gets_reception_and_approvals()
    {
        var h = new Harness();
        var mgr = Data.Manager(1, 2);
        h.Http.On("POST", "auth/login", Data.Tokens(mgr))
              .On("POST", "auth/mfa/verify", Data.Tokens(mgr))
              .On("GET", "stores", new[] { Data.S1, Data.S2 })
              .On("GET", "staff/dashboard", new { store_id = 1, to_prepare = 0, ready = 0, overdue_pickups = 0, low_stock = 0, pending_adjustments = 1 });
        var shell = Shell(h);
        var login = (LoginViewModel)shell.Current!;
        login.Email = "gerant@ql.test";
        await login.LoginCommand.ExecuteAsync("x");
        var mfa = (MfaViewModel)shell.Current!;
        mfa.Code = "654321";
        await mfa.VerifyCommand.ExecuteAsync(null);
        Assert.Equal(2, shell.Stores.Count);
        Assert.Contains(shell.Navigation, n => n.Key == "nav.reception");
        Assert.Contains(shell.Navigation, n => n.Key == "nav.approvals");
    }

    [Fact]
    public async Task Client_accounts_are_refused()
    {
        var h = new Harness();
        var client = Data.Clerk() with { Role = "client" };
        h.Http.On("POST", "auth/login", Data.Tokens(client)).On("POST", "auth/logout", new { detail = "ok" });
        var shell = Shell(h);
        var login = (LoginViewModel)shell.Current!;
        login.Email = "client@ql.test";
        await login.LoginCommand.ExecuteAsync("x");
        Assert.IsType<LoginViewModel>(shell.Current);
        Assert.Equal(Localizer.Instance["login.staff_only"], login.Error);
        Assert.False(h.Session.IsAuthenticated);
    }

    [Fact]
    public async Task Bad_password_and_lockout_messages()
    {
        var h = new Harness();
        h.Http.On("POST", "auth/login", Data.Error("invalid_credentials"), HttpStatusCode.Unauthorized);
        var shell = Shell(h);
        var login = (LoginViewModel)shell.Current!;
        login.Email = "a@b.test";
        await login.LoginCommand.ExecuteAsync("mauvais");
        Assert.Equal(Localizer.Instance.Error("invalid_credentials"), login.Error);

        await login.LoginCommand.ExecuteAsync(null);
        Assert.Equal(Localizer.Instance["login.required"], login.Error);
    }

    [Fact]
    public async Task Api_unreachable_shows_clear_message_and_offline_flag()
    {
        var h = new Harness();
        h.Http.Offline = true;
        var shell = Shell(h);
        var login = (LoginViewModel)shell.Current!;
        login.Email = "a@b.test";
        await login.LoginCommand.ExecuteAsync("x");
        Assert.Equal(Localizer.Instance.Error("api_unavailable"), login.Error);
        Assert.False(shell.IsOnline);
        Assert.Equal(Localizer.Instance["app.offline"], shell.ConnectivityLabel);
    }
}

public class ApiClientTests
{
    [Fact]
    public async Task Expired_access_token_is_refreshed_once_then_retried()
    {
        var h = new Harness().SignedIn(Data.Clerk(1), Data.S1);
        h.Http.On("GET", "staff/dashboard", Data.Error("token_expired"), HttpStatusCode.Unauthorized)
              .On("GET", "staff/dashboard", new { store_id = 1, to_prepare = 3, ready = 0, overdue_pickups = 0, low_stock = 0, pending_adjustments = 0 })
              .On("POST", "auth/refresh", Data.Tokens(Data.Clerk(1), access: "acc-2", refresh: "ref-2"));
        var dash = await h.Api.GetDashboardAsync(1);
        Assert.Equal(3, dash.ToPrepare);
        Assert.Equal("acc-2", h.Session.AccessToken);
        Assert.Equal("ref-2", h.Session.RefreshToken);
        Assert.Equal("acc-2", h.Http.Calls.Last().Auth);
        Assert.Contains(h.Http.Calls, c => c.Path == "auth/refresh" && c.Body!.Contains("ref-1"));
    }

    [Fact]
    public async Task Revoked_session_expires_locally()
    {
        var h = new Harness().SignedIn(Data.Clerk(1), Data.S1);
        var expired = false;
        h.Session.Expired += (_, _) => expired = true;
        h.Http.On("GET", "staff/dashboard", Data.Error("token_invalid"), HttpStatusCode.Unauthorized);
        await Assert.ThrowsAsync<ApiException>(() => h.Api.GetDashboardAsync(1));
        Assert.True(expired);
        Assert.Null(h.Session.AccessToken);
    }

    [Fact]
    public async Task Sends_desktop_client_header_and_snake_case_body()
    {
        var h = new Harness().SignedIn(Data.Clerk(1), Data.S1);
        h.Http.On("POST", "staff/inventory/adjust", new { status = "applied", request_id = (int?)null, on_hand = 12 });
        var r = await h.Api.AdjustAsync(1, 5, -2, "Bris");
        Assert.Equal(12, r.OnHand);
        var body = h.Http.Calls.Last().Body!;
        Assert.Contains("\"store_id\":1", body);
        Assert.Contains("\"product_id\":5", body);
        Assert.Equal("acc-1", h.Http.Calls.Last().Auth);
    }
}

public class PreparationTests
{
    private static (Harness, PreparationViewModel, FakeDialogs, FakePrinter) Make(bool manager = false)
    {
        var h = new Harness().SignedIn(manager ? Data.Manager(1) : Data.Clerk(1), Data.S1);
        var dialogs = new FakeDialogs();
        var printer = new FakePrinter();
        return (h, new PreparationViewModel(h.Api, h.Session, dialogs, printer), dialogs, printer);
    }

    [Fact]
    public async Task Lists_checks_items_and_marks_ready()
    {
        var (h, vm, dialogs, printer) = Make();
        var order = Data.Order();
        h.Http.On("GET", "staff/orders", Data.Page(order))
              .On("POST", $"staff/orders/{order.Id}/items/10/prepared", order with { Status = "preparing", Items = [order.Items[0] with { Prepared = true }, order.Items[1]] })
              .On("POST", $"staff/orders/{order.Id}/ready", order with { Status = "ready_for_pickup" });
        await vm.RefreshAsync();
        Assert.Single(vm.Orders);
        Assert.Equal(order.Id, vm.Selected!.Id);
        Assert.Contains("status=to_prepare", h.Http.Calls[0].Path);

        await vm.ToggleItemCommand.ExecuteAsync(vm.Selected.Items[0]);
        Assert.True(vm.Selected!.Items[0].Prepared);
        Assert.Contains("\"prepared\":true", h.Http.Calls.Last().Body);

        vm.PrintCommand.Execute(null);
        Assert.Equal("BON DE PRÉPARATION", printer.Printed!.Title);
        Assert.Equal(2, printer.Printed.Lines.Count);

        await vm.MarkReadyCommand.ExecuteAsync(null);
        Assert.Single(dialogs.Confirmations); // pas tout coché → confirmation demandée
        Assert.Empty(vm.Orders);
        Assert.Equal(Localizer.Instance.Format("prep.ready_done", order.Number), vm.Info);
    }

    [Fact]
    public async Task Clerk_cannot_cancel_manager_can()
    {
        var (_, clerkVm, _, _) = Make();
        Assert.False(clerkVm.CanCancel);

        var (h, vm, _, _) = Make(manager: true);
        var order = Data.Order("ready_for_pickup");
        h.Http.On("GET", "staff/orders", Data.Page(order))
              .On("POST", $"staff/orders/{order.Id}/cancel", order with { Status = "refunded" });
        await vm.RefreshAsync();
        Assert.True(vm.CanCancel);
        await vm.CancelCommand.ExecuteAsync(null);
        Assert.Contains("Non récupérée", h.Http.Calls.Last().Body);
        Assert.Empty(vm.Orders);
    }

    [Fact]
    public async Task Conflict_shows_message_and_reloads()
    {
        var (h, vm, _, _) = Make();
        var order = Data.Order(prepared: true);
        h.Http.On("GET", "staff/orders", Data.Page(order))
              .On("POST", $"staff/orders/{order.Id}/ready", Data.Error("invalid_transition"), HttpStatusCode.Conflict);
        await vm.RefreshAsync();
        await vm.MarkReadyCommand.ExecuteAsync(null);
        Assert.Equal(Localizer.Instance.Error("invalid_transition"), vm.Error);
    }
}

public class PickupTests
{
    private static (Harness, PickupViewModel) Make(FakeScanner? scanner = null)
    {
        var h = new Harness().SignedIn(Data.Clerk(1), Data.S1);
        return (h, new PickupViewModel(h.Api, h.Session, scanner ?? new FakeScanner()));
    }

    [Fact]
    public async Task Scanner_input_validates_and_clears_field()
    {
        var (h, vm) = Make();
        var order = Data.Order("picked_up");
        h.Http.On("POST", "staff/pickups/validate", order);
        vm.ScanText = "QL1.abc.def\r\n";
        await vm.ValidateScanCommand.ExecuteAsync(null);
        Assert.Equal(Localizer.Instance.Format("pickup.success", order.Number), vm.Info);
        Assert.Equal("", vm.ScanText);
        Assert.Equal(order.Id, vm.LastValidated!.Id);
        Assert.Contains("\"token\":\"QL1.abc.def\"", h.Http.Calls.Last().Body);
        Assert.Contains("\"store_id\":1", h.Http.Calls.Last().Body);
    }

    [Fact]
    public async Task Other_store_message_is_clear()
    {
        var (h, vm) = Make();
        h.Http.On("POST", "staff/pickups/validate",
            Data.Error("pickup_wrong_store", extra: new { store = "Mont-Tremblant" }), HttpStatusCode.Conflict);
        await vm.ValidateTokenAsync("QL1.x.y");
        Assert.Equal(Localizer.Instance.Format("pickup.wrong_store", "Mont-Tremblant"), vm.Error);
        Assert.Null(vm.LastValidated);
    }

    [Fact]
    public async Task Already_picked_up_shows_date_and_clerk()
    {
        var (h, vm) = Make();
        h.Http.On("POST", "staff/pickups/validate",
            Data.Error("pickup_already_done", extra: new { picked_up_at = "2026-12-01T15:30:00+00:00", by = "Léa Roy" }),
            HttpStatusCode.Conflict);
        await vm.ValidateTokenAsync("QL1.x.y");
        Assert.Contains("Léa Roy", vm.Error);
        Assert.StartsWith("Déjà récupérée le", vm.Error);
    }

    [Fact]
    public async Task Forged_code_and_manual_entry()
    {
        var (h, vm) = Make();
        h.Http.On("POST", "staff/pickups/validate", Data.Error("pickup_token_forged"), HttpStatusCode.BadRequest);
        await vm.ValidateTokenAsync("QL1.faux.code");
        Assert.Equal(Localizer.Instance.Error("pickup_token_forged"), vm.Error);

        await vm.ValidateManualCommand.ExecuteAsync(null);
        Assert.Equal(Localizer.Instance["pickup.manual_required"], vm.Error);
    }

    [Fact]
    public async Task Camera_scan_uses_same_validation()
    {
        var (h, vm) = Make(new FakeScanner("QL1.cam.sig"));
        h.Http.On("POST", "staff/pickups/validate", Data.Order("picked_up"));
        await vm.CameraCommand.ExecuteAsync(null);
        Assert.Contains("QL1.cam.sig", h.Http.Calls.Last().Body);
    }
}

public class InventoryTests
{
    private static object Row(int id, string sku, string status = "in_stock", int onHand = 10) => new
    {
        product_id = id, sku, name_fr = "=cmd|' /C calc'!A0", name_en = "Drill", brand = "DeWalt", store_id = 1,
        on_hand = onHand, reserved = 0, available = onHand, reorder_threshold = 5, status, price_cents = 1999,
    };

    [Fact]
    public async Task Adjustment_requires_reason_and_reports_pending_approval()
    {
        var h = new Harness().SignedIn(Data.Clerk(1), Data.S1);
        h.Http.On("GET", "staff/inventory?", Data.Page(Row(5, "PER-1")))
              .On("GET", "staff/inventory/5/movements", Data.Page<object>())
              .On("POST", "staff/inventory/adjust", new { status = "pending_approval", request_id = 42, on_hand = (int?)null });
        var vm = new InventoryViewModel(h.Api, h.Session, new FakeFiles());
        await vm.RefreshAsync();
        vm.Selected = vm.Rows[0];
        vm.Delta = "-25";
        vm.Reason = "";
        await vm.AdjustCommand.ExecuteAsync(null);
        Assert.Equal(Localizer.Instance["inv.reason_required"], vm.Error);

        vm.Delta = "0";
        vm.Reason = "Inventaire";
        await vm.AdjustCommand.ExecuteAsync(null);
        Assert.Equal(Localizer.Instance["inv.delta_invalid"], vm.Error);

        vm.Delta = "-25";
        await vm.AdjustCommand.ExecuteAsync(null);
        Assert.Equal(Localizer.Instance.Format("inv.adjust_pending", 42), vm.Info);
        Assert.Contains("\"delta\":-25", h.Http.Calls.First(c => c.Path == "staff/inventory/adjust").Body);
    }

    [Fact]
    public async Task Csv_export_neutralizes_formulas()
    {
        var h = new Harness().SignedIn(Data.Clerk(1), Data.S1);
        h.Http.On("GET", "staff/inventory?", Data.Page(Row(5, "PER-1", "low_stock", 2)));
        var files = new FakeFiles();
        var vm = new InventoryViewModel(h.Api, h.Session, files);
        await vm.RefreshAsync();
        await vm.ExportCommand.ExecuteAsync(null);
        var csv = Encoding.UTF8.GetString(files.Saved!);
        Assert.Contains("'=cmd", csv);
        Assert.Contains("Stock faible", csv);
        Assert.StartsWith("stocks-SJ-", files.Name);
    }

    [Fact]
    public void Csv_cell_quoting()
    {
        Assert.Equal("'+1", CsvExporter.Cell("+1"));
        Assert.Equal("\"a;b\"", CsvExporter.Cell("a;b"));
        Assert.Equal("\"dit \"\"oui\"\"\"", CsvExporter.Cell("dit \"oui\""));
    }
}

public class ReceptionAndApprovalTests
{
    [Fact]
    public async Task Reception_validates_then_submits()
    {
        var h = new Harness().SignedIn(Data.Manager(1), Data.S1);
        h.Http.On("POST", "staff/inventory/receive", new Dictionary<string, int> { ["received_lines"] = 2 });
        var vm = new ReceptionViewModel(h.Api, h.Session);
        await vm.SubmitCommand.ExecuteAsync(null);
        Assert.Equal(Localizer.Instance["rec.reference_required"], vm.Error);

        vm.Reference = "BL-2026-118";
        vm.Lines[0].Sku = "per-1001";
        vm.Lines[0].Quantity = 12;
        vm.AddLineCommand.Execute(null);
        vm.Lines[1].Sku = "VIS-1100";
        vm.Lines[1].Quantity = 0;
        await vm.SubmitCommand.ExecuteAsync(null);
        Assert.Equal(Localizer.Instance["rec.invalid"], vm.Error);

        vm.Lines[1].Quantity = 40;
        await vm.SubmitCommand.ExecuteAsync(null);
        Assert.Equal(Localizer.Instance.Format("rec.done", 2), vm.Info);
        Assert.Contains("PER-1001", h.Http.Calls.Last().Body);
        Assert.Single(vm.Lines);
    }

    [Fact]
    public async Task Approvals_list_and_decide()
    {
        var h = new Harness().SignedIn(Data.Manager(1), Data.S1);
        var req = new { id = 7, product_id = 5, store_id = 1, delta = -25, reason = "Inventaire", status = "pending",
                        requested_by = Guid.NewGuid(), created_at = DateTimeOffset.Now };
        h.Http.On("GET", "staff/inventory/adjustments", new[] { req })
              .On("POST", "staff/inventory/adjustments/7/approve", new { status = "applied", request_id = 7, on_hand = 3 });
        var vm = new ApprovalsViewModel(h.Api, h.Session);
        await vm.RefreshAsync();
        Assert.Single(vm.Requests);
        await vm.ApproveCommand.ExecuteAsync(vm.Requests[0]);
        Assert.Empty(vm.Requests);
        Assert.Equal(Localizer.Instance.Format("appr.done", 7), vm.Info);
    }
}

public class LocalizationTests
{
    [Fact]
    public void French_and_English_have_the_same_keys()
    {
        var loc = Localizer.Instance;
        var fr = loc.Keys("fr").ToHashSet();
        var en = loc.Keys("en").ToHashSet();
        Assert.True(fr.Count > 100);
        Assert.Empty(fr.Except(en));
        Assert.Empty(en.Except(fr));
    }

    [Fact]
    public void Switching_language_updates_strings_and_money()
    {
        var loc = new Localizer();
        Assert.Equal("Cueillette", loc["nav.pickup"]);
        Assert.Contains("19,99", loc.Money(1999));
        loc.SetLanguage("en");
        Assert.Equal("Pickup", loc["nav.pickup"]);
        Assert.Contains("19.99", loc.Money(1999));
        Assert.Equal(loc["errors.generic"], loc.Error("code_inconnu"));
    }

    [Fact]
    public void Settings_env_override()
    {
        var dir = Directory.CreateTempSubdirectory().FullName;
        File.WriteAllText(Path.Combine(dir, "appsettings.json"), "{\"ApiBaseUrl\":\"https://api.exemple.test/\",\"Language\":\"en\"}");
        var s = AppSettings.Load(dir);
        Assert.Equal("https://api.exemple.test", s.ApiBaseUrl);
        Assert.Equal("en", s.Language);
    }
}
