using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Media;
using Microsoft.Win32;
using QL.Desktop.Core.Services;

namespace QL.Desktop.Services;

public sealed class WpfDialogService : IDialogService
{
    private static string Title => Localizer.Instance["app.title"];

    public Task<bool> ConfirmAsync(string message) =>
        Task.FromResult(MessageBox.Show(Application.Current.MainWindow, message, Title, MessageBoxButton.YesNo,
            MessageBoxImage.Question) == MessageBoxResult.Yes);

    public Task<string?> PromptAsync(string message, string? initial = null)
    {
        var box = new TextBox { Text = initial ?? "", MinWidth = 320, Margin = new Thickness(0, 8, 0, 12) };
        var ok = new Button { Content = Localizer.Instance["app.confirm"], IsDefault = true, MinWidth = 90 };
        var cancel = new Button { Content = Localizer.Instance["app.cancel"], IsCancel = true, MinWidth = 90, Margin = new Thickness(8, 0, 0, 0) };
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        buttons.Children.Add(ok);
        buttons.Children.Add(cancel);
        var panel = new StackPanel { Margin = new Thickness(16) };
        panel.Children.Add(new TextBlock { Text = message, TextWrapping = TextWrapping.Wrap });
        panel.Children.Add(box);
        panel.Children.Add(buttons);
        var window = new Window
        {
            Title = Title, Content = panel, SizeToContent = SizeToContent.WidthAndHeight, ResizeMode = ResizeMode.NoResize,
            Owner = Application.Current.MainWindow, WindowStartupLocation = WindowStartupLocation.CenterOwner,
        };
        ok.Click += (_, _) => window.DialogResult = true;
        window.Loaded += (_, _) => box.Focus();
        return Task.FromResult(window.ShowDialog() == true ? box.Text : null);
    }
}

public sealed class WpfFileSaveService : IFileSaveService
{
    public async Task<string?> SaveAsync(string suggestedName, byte[] content, string filter)
    {
        var dialog = new SaveFileDialog { FileName = suggestedName, Filter = filter, AddExtension = true };
        if (dialog.ShowDialog(Application.Current.MainWindow) != true) return null;
        await File.WriteAllBytesAsync(dialog.FileName, content);
        return dialog.FileName;
    }
}

/// <summary>Impression du bon de préparation (FlowDocument + boîte d'impression Windows).</summary>
public sealed class WpfPrintService : IPrintService
{
    public void PrintPickingSlip(PickingSlip slip)
    {
        var dialog = new PrintDialog();
        if (dialog.ShowDialog() != true) return;
        var doc = new FlowDocument
        {
            FontFamily = new FontFamily("Segoe UI"), FontSize = 12, PagePadding = new Thickness(48),
            ColumnWidth = dialog.PrintableAreaWidth,
        };
        doc.Blocks.Add(new Paragraph(new Bold(new Run(slip.Title))) { FontSize = 20 });
        foreach (var line in slip.Header) doc.Blocks.Add(new Paragraph(new Run(line)) { Margin = new Thickness(0) });
        var table = new Table { CellSpacing = 0, Margin = new Thickness(0, 16, 0, 0) };
        table.Columns.Add(new TableColumn { Width = new GridLength(40) });
        table.Columns.Add(new TableColumn { Width = new GridLength(120) });
        table.Columns.Add(new TableColumn { Width = new GridLength(1, GridUnitType.Star) });
        table.Columns.Add(new TableColumn { Width = new GridLength(60) });
        var group = new TableRowGroup();
        group.Rows.Add(Row(true, "☐", "SKU", "Produit / Product", "Qté"));
        foreach (var (sku, name, qty) in slip.Lines) group.Rows.Add(Row(false, "☐", sku, name, qty.ToString()));
        table.RowGroups.Add(group);
        doc.Blocks.Add(table);
        dialog.PrintDocument(((IDocumentPaginatorSource)doc).DocumentPaginator, slip.Title);
    }

    private static TableRow Row(bool header, params string[] cells)
    {
        var row = new TableRow();
        foreach (var c in cells)
        {
            var p = new Paragraph(new Run(c)) { Margin = new Thickness(4) };
            if (header) p.FontWeight = FontWeights.Bold;
            row.Cells.Add(new TableCell(p) { BorderBrush = Brushes.Gray, BorderThickness = new Thickness(0, 0, 0, 1) });
        }
        return row;
    }
}
