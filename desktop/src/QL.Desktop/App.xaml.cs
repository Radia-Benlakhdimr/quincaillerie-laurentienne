using System.Windows;
using System.Windows.Threading;
using QL.Desktop.Core.Services;
using QL.Desktop.Core.ViewModels;
using QL.Desktop.Services;

namespace QL.Desktop;

/// <summary>Point d'entrée : compose les services (injection manuelle, simple à expliquer).</summary>
public partial class App : Application
{
    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        DispatcherUnhandledException += OnUnhandled;

        var settings = AppSettings.Load();
        var session = new Session();
        var client = ApiClient.Create(settings, session);
        var api = new StaffApi(client);
        var platform = new ShellViewModel.Platform(
            new WpfDialogService(), new WpfFileSaveService(), new WpfPrintService(), new WebcamQrScanner());

        var shell = new ShellViewModel(api, session, settings, platform, client);
        var window = new MainWindow { DataContext = shell };
        MainWindow = window;
        window.Show();
    }

    private void OnUnhandled(object sender, DispatcherUnhandledExceptionEventArgs e)
    {
        // Aucun détail technique (ni jeton) n'est affiché à l'employé.
        MessageBox.Show(Localizer.Instance["errors.generic"], Localizer.Instance["app.title"],
            MessageBoxButton.OK, MessageBoxImage.Warning);
        e.Handled = true;
    }
}
