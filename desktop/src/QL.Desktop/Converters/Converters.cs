using System.Globalization;
using System.Windows;
using System.Windows.Data;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using QL.Desktop.Core.Services;
using ZXing;
using ZXing.Common;
using ZXing.Rendering;

namespace QL.Desktop.Converters;

public sealed class InverseBoolConverter : IValueConverter
{
    public object Convert(object value, Type t, object p, CultureInfo c) => value is not true;
    public object ConvertBack(object value, Type t, object p, CultureInfo c) => value is not true;
}

public sealed class InverseBoolToVisibilityConverter : IValueConverter
{
    public object Convert(object value, Type t, object p, CultureInfo c) => value is true ? Visibility.Collapsed : Visibility.Visible;
    public object ConvertBack(object value, Type t, object p, CultureInfo c) => throw new NotSupportedException();
}

/// <summary>Visible si la valeur n'est pas nulle ni vide (bandeaux d'erreur, panneaux facultatifs).
/// ConverterParameter=invert : l'inverse (visible quand c'est vide).</summary>
public sealed class NullToVisibilityConverter : IValueConverter
{
    public object Convert(object value, Type t, object p, CultureInfo c)
    {
        var empty = value is null || value is string { Length: 0 };
        if (p is "invert") empty = !empty;
        return empty ? Visibility.Collapsed : Visibility.Visible;
    }

    public object ConvertBack(object value, Type t, object p, CultureInfo c) => throw new NotSupportedException();
}

/// <summary>Cents → montant localisé (19,99 $ / $19.99).</summary>
public sealed class MoneyConverter : IValueConverter
{
    public object Convert(object value, Type t, object p, CultureInfo c) => value is int cents ? Localizer.Instance.Money(cents) : "";
    public object ConvertBack(object value, Type t, object p, CultureInfo c) => throw new NotSupportedException();
}

/// <summary>Code de statut (paid, low_stock…) → libellé traduit.</summary>
public sealed class StatusConverter : IValueConverter
{
    public object Convert(object value, Type t, object p, CultureInfo c) => value is string s ? Localizer.Instance.Status(s) : "";
    public object ConvertBack(object value, Type t, object p, CultureInfo c) => throw new NotSupportedException();
}

public sealed class DateConverter : IValueConverter
{
    public object Convert(object value, Type t, object p, CultureInfo c) => Localizer.Instance.Date(value as DateTimeOffset?);
    public object ConvertBack(object value, Type t, object p, CultureInfo c) => throw new NotSupportedException();
}

/// <summary>Texte → image de code QR (ZXing.Net), utilisé pour l'URI otpauth de la MFA.</summary>
public sealed class QrImageConverter : IValueConverter
{
    public object? Convert(object value, Type t, object p, CultureInfo c)
    {
        if (value is not string text || text.Length == 0) return null;
        var writer = new BarcodeWriterPixelData
        {
            Format = BarcodeFormat.QR_CODE,
            Options = new EncodingOptions { Width = 200, Height = 200, Margin = 1 },
        };
        PixelData pixels = writer.Write(text);
        return BitmapSource.Create(pixels.Width, pixels.Height, 96, 96, PixelFormats.Bgra32, null,
            pixels.Pixels, pixels.Width * 4);
    }

    public object ConvertBack(object value, Type t, object p, CultureInfo c) => throw new NotSupportedException();
}
