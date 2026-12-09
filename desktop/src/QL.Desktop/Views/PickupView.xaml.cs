using System.Windows.Controls;

namespace QL.Desktop.Views;

public partial class PickupView : UserControl
{
    public PickupView()
    {
        InitializeComponent();
        // Le curseur reste dans la case : le lecteur portatif peut balayer immédiatement.
        Loaded += (_, _) => ScanBox.Focus();
    }
}
