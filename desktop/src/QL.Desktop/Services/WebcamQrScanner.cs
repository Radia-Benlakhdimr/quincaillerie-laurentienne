using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using OpenCvSharp;
using OpenCvSharp.WpfExtensions;
using QL.Desktop.Core.Services;
using ZXing;
using ZXing.Common;
using Window = System.Windows.Window;

namespace QL.Desktop.Services;

/// <summary>
/// Lecture d'un code QR par webcam (A-PCK-02) : OpenCvSharp capture les images,
/// ZXing.Net les décode. Le lecteur portatif USB (mode clavier) reste la méthode
/// principale ; la caméra est une solution de rechange.
/// </summary>
public sealed class WebcamQrScanner : IQrScanner
{
    // Détection faite une seule fois (ouvrir la caméra est coûteux).
    private readonly Lazy<bool> _available = new(() =>
    {
        try
        {
            using var probe = new VideoCapture(0, VideoCaptureAPIs.DSHOW);
            return probe.IsOpened();
        }
        catch (Exception)
        {
            return false;
        }
    });

    public bool IsAvailable => _available.Value;

    public async Task<string?> ScanAsync(CancellationToken ct = default)
    {
        var preview = new Image { Width = 480, Height = 360, Stretch = Stretch.Uniform };
        var hint = new TextBlock { Text = Localizer.Instance["pickup.scan_hint"], TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 8, 0, 8) };
        var cancel = new Button { Content = Localizer.Instance["app.cancel"], IsCancel = true, HorizontalAlignment = HorizontalAlignment.Right };
        var panel = new StackPanel { Margin = new Thickness(12) };
        panel.Children.Add(preview);
        panel.Children.Add(hint);
        panel.Children.Add(cancel);
        var window = new Window
        {
            Title = Localizer.Instance["pickup.camera"], Content = panel, SizeToContent = SizeToContent.WidthAndHeight,
            Owner = Application.Current.MainWindow, WindowStartupLocation = WindowStartupLocation.CenterOwner,
        };
        using var stop = CancellationTokenSource.CreateLinkedTokenSource(ct);
        string? result = null;
        window.Closed += (_, _) => stop.Cancel();

        var loop = Task.Run(() =>
        {
            using var capture = new VideoCapture(0, VideoCaptureAPIs.DSHOW);
            if (!capture.IsOpened())
            {
                window.Dispatcher.Invoke(() =>
                {
                    MessageBox.Show(window, Localizer.Instance["pickup.camera_unavailable"]);
                    window.Close();
                });
                return;
            }
            var reader = new BarcodeReaderGeneric
            {
                AutoRotate = true,
                Options = new DecodingOptions { PossibleFormats = [BarcodeFormat.QR_CODE], TryHarder = true },
            };
            using var frame = new Mat();
            using var gray = new Mat();
            while (!stop.IsCancellationRequested)
            {
                if (!capture.Read(frame) || frame.Empty()) continue;
                Cv2.CvtColor(frame, gray, ColorConversionCodes.BGR2GRAY);
                var bytes = new byte[gray.Total()];
                System.Runtime.InteropServices.Marshal.Copy(gray.Data, bytes, 0, bytes.Length);
                var decoded = reader.Decode(new RGBLuminanceSource(bytes, gray.Width, gray.Height,
                    RGBLuminanceSource.BitmapFormat.Gray8));
                var image = frame.ToBitmapSource();
                image.Freeze();
                window.Dispatcher.Invoke(() => preview.Source = image);
                if (decoded?.Text is { Length: > 0 } text)
                {
                    result = text;
                    window.Dispatcher.Invoke(window.Close);
                    return;
                }
            }
        }, stop.Token);

        window.ShowDialog();
        stop.Cancel();
        try
        {
            await loop;
        }
        catch (OperationCanceledException)
        {
        }
        return result;
    }
}
