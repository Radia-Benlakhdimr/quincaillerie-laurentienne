using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using QL.Desktop.Core.ViewModels;

namespace QL.Desktop.Views;

public partial class DashboardView : UserControl
{
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(60) };

    public DashboardView()
    {
        InitializeComponent();
        // Actualisation automatique chaque minute tant que l'écran est visible
        _timer.Tick += async (_, _) => { if (DataContext is DashboardViewModel vm) await vm.RefreshAsync(); };
        Loaded += (_, _) => _timer.Start();
        Unloaded += (_, _) => _timer.Stop();
    }

    private async void OnRefresh(object sender, RoutedEventArgs e)
    {
        if (DataContext is DashboardViewModel vm) await vm.RefreshAsync();
    }
}
