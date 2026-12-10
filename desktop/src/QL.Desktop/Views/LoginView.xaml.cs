using System.Windows;
using System.Windows.Controls;
using QL.Desktop.Core.ViewModels;

namespace QL.Desktop.Views;

public partial class LoginView : UserControl
{
    public LoginView()
    {
        InitializeComponent();
        Loaded += (_, _) => EmailBox.Focus();
    }

    private async void OnLogin(object sender, RoutedEventArgs e)
    {
        if (DataContext is not LoginViewModel vm) return;
        var password = PasswordBox.Password;
        PasswordBox.Clear(); // ne reste jamais en mémoire dans le contrôle
        await vm.LoginCommand.ExecuteAsync(password);
    }
}
