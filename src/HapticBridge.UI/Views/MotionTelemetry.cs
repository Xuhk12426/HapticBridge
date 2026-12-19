using System.Globalization;
using HapticBridge.Integrations.VIIPER;

namespace HapticBridge.UI.Views;

public sealed class MotionTelemetry : Avalonia.Controls.Control
{
    private static readonly Brush[] Axes = new[] { "#F1A4A5", "#A7D7AC", "#A4C9FB" }
        .Select(ColorBrush).ToArray();
    private static readonly Brush[] LightAxes = new[] { "#A32637", "#1D7042", "#165AB0" }
        .Select(ColorBrush).ToArray();
    private static readonly string[] AxisNames = ["X", "Y", "Z"];
    private static readonly Typeface Face = new("Segoe UI");
    private static readonly Typeface Number = new("Consolas");
    private (DiagnosticAxes Gyro, DiagnosticAxes Accel, bool Available) _state;

    internal void Display(DualSenseDiagnosticReport report, bool available)
    {
        var next = (report.Gyroscope, report.Accelerometer, available);
        if (next == _state) return;
        ToolTip.SetTip(this, available ? $"Gyro {report.Gyroscope} · Acceleration {report.Accelerometer}" : "Motion report unavailable");
        _state = next;
        InvalidateVisual();
    }

    public override void Render(DrawingContext context)
    {
        Brush primary = this.FindResource("TextPrimaryBrush") as Brush ?? Brushes.White;
        Brush muted = this.FindResource("TextSecondaryBrush") as Brush ?? Brushes.LightGray;
        var axes = ActualThemeVariant == Avalonia.Styling.ThemeVariant.Light ? LightAxes : Axes;
        Brush track = this.FindResource("CardBorderBrush") as Brush ?? Brushes.DarkSlateGray;
        Group("Gyroscope · °/s", 0, _state.Gyro, 16, 720);
        Group("Acceleration with gravity · g", Bounds.Height / 2, _state.Accel, 8192, 2);

        void Group(string title, double top, DiagnosticAxes values, int denominator, int range)
        {
            Text(title, 0, top, 11, muted, Face);
            for (int i = 0; i < 3; i++)
            {
                double y = top + 15 + i * (Bounds.Height < 160 ? 15 : 19);
                double value = (i == 0 ? values.X : i == 1 ? values.Y : values.Z) / (double)denominator;
                Text(AxisNames[i], 0, y, 11, axes[i], Face);
                double railWidth = Math.Max(12, Bounds.Width - 89);
                double middle = 17 + railWidth / 2;
                context.DrawRectangle(track, null, new Rect(17, y + 6, railWidth, 4), 2, 2);
                if (_state.Available)
                {
                    double extent = Math.Clamp(value / range, -1, 1) * railWidth / 2;
                    context.DrawRectangle(axes[i], null, new Rect(middle + Math.Min(extent, 0), y + 6,
                        Math.Abs(extent), 4), 2, 2);
                }
                context.DrawRectangle(muted, null, new Rect(middle - 0.5, y + 4, 1, 8));
                Text(_state.Available ? value.ToString("+0.00;-0.00;0.00", CultureInfo.InvariantCulture) : "—",
                    Bounds.Width - 68, y, 11, primary, Number);
            }
        }
        void Text(string label, double x, double y, double size, Brush ink, Typeface typeface) =>
            context.DrawText(new FormattedText(label, CultureInfo.CurrentUICulture, FlowDirection.LeftToRight,
                typeface, size, ink), new Point(x, y));
    }

    private static Brush ColorBrush(string hex)
    {
        var brush = SolidColorBrush.Parse(hex);
        return brush;
    }
}
