using System.Globalization;
using System.Text;
using QL.Desktop.Core.Models;

namespace QL.Desktop.Core.Services;

// Abstractions implémentées par le projet WPF : les ViewModels restent testables sans fenêtre.

public interface IDialogService
{
    Task<bool> ConfirmAsync(string message);
    Task<string?> PromptAsync(string message, string? initial = null);
}

public interface IFileSaveService
{
    /// <summary>Demande où enregistrer ; renvoie le chemin choisi ou null si annulé.</summary>
    Task<string?> SaveAsync(string suggestedName, byte[] content, string filter);
}

public interface IPrintService
{
    void PrintPickingSlip(PickingSlip slip);
}

public interface IQrScanner
{
    bool IsAvailable { get; }
    /// <summary>Ouvre la caméra et renvoie le texte du premier code QR lu (null si annulé).</summary>
    Task<string?> ScanAsync(CancellationToken ct = default);
}

/// <summary>Contenu imprimable d'un bon de préparation (A.8.3).</summary>
public sealed record PickingSlip(string Title, IReadOnlyList<string> Header, IReadOnlyList<(string Sku, string Name, int Qty)> Lines);

public static class PickingSlipBuilder
{
    public static PickingSlip Build(StaffOrder order, Store store, Localizer loc, DateTimeOffset now)
    {
        var header = new List<string>
        {
            loc.Format("slip.store", store.Name),
            loc.Format("slip.order", order.Number),
            loc.Format("slip.customer", order.CustomerLastName ?? "—"),
            loc.Format("slip.printed", loc.Date(now)),
        };
        var lines = order.Items
            .OrderBy(i => i.SkuSnapshot, StringComparer.Ordinal)
            .Select(i => (i.SkuSnapshot, i.ProductNameSnapshot, i.Quantity))
            .ToList();
        return new PickingSlip(loc["slip.title"], header, lines);
    }
}

/// <summary>Export CSV protégé contre l'injection de formules (=, +, -, @) dans Excel.</summary>
public static class CsvExporter
{
    public static byte[] Inventory(IEnumerable<InventoryRow> rows, Localizer loc)
    {
        var sb = new StringBuilder();
        sb.AppendLine(string.Join(';', "SKU", loc["prep.product"], loc["inv.brand"], loc["inv.on_hand"],
            loc["inv.reserved"], loc["inv.available"], loc["inv.threshold"], loc["prep.status"]));
        foreach (var r in rows)
        {
            sb.AppendLine(string.Join(';',
                Cell(r.Sku), Cell(loc.Language == "en" ? r.NameEn : r.NameFr), Cell(r.Brand),
                r.OnHand.ToString(CultureInfo.InvariantCulture), r.Reserved.ToString(CultureInfo.InvariantCulture),
                r.Available.ToString(CultureInfo.InvariantCulture), r.ReorderThreshold.ToString(CultureInfo.InvariantCulture),
                Cell(loc.Status(r.Status))));
        }
        // BOM UTF-8 : Excel affiche correctement les accents.
        return Encoding.UTF8.GetPreamble().Concat(Encoding.UTF8.GetBytes(sb.ToString())).ToArray();
    }

    public static string Cell(string? value)
    {
        var v = value ?? "";
        if (v.Length > 0 && "=+-@\t\r".Contains(v[0])) v = "'" + v;
        if (v.Contains(';') || v.Contains('"') || v.Contains('\n'))
            v = "\"" + v.Replace("\"", "\"\"") + "\"";
        return v;
    }
}
