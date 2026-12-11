using System.Globalization;
using System.Windows;
using System.Windows.Media;
using HapticBridge.Integrations.VIIPER;

namespace HapticBridge.UI.Views;

public sealed class MotionTelemetry : FrameworkElement
{
    private static readonly Brush[] Axes = new[] { "#F1A4A5", "#A7D7AC", "#A4C9FB" }
        .Select(ColorBrush).ToArray();
    private static readonly string[] AxisNames = ["X", "Y", "Z"];
    private static readonly Typeface Face = new("Segoe UI");
    private static readonly Typeface Number = new("Consolas");
    private (DiagnosticAxes Gyro, DiagnosticAxes Accel, bool Available) _state;

    public MotionTelemetry()
    {
        ToolTip = "Motion report";
        ToolTipOpening += (_, _) =>
        {
            ToolTip = _state.Available
                ? $"Encoded counts (X, Y, Z)\nGyroscope {_state.Gyro.X}, {_state.Gyro.Y}, {_state.Gyro.Z}" +
                  $"\nAcceleration {_state.Accel.X}, {_state.Accel.Y}, {_state.Accel.Z}"
                : "Motion report unavailable";
        };
    }

    internal void Display(DualSenseDiagnosticReport report, bool available)
    {
        var next = (report.Gyroscope, report.Accelerometer, available);
        if (next == _state) return;
        _state = next;
        InvalidateVisual();
    }

    protected override void OnRender(DrawingContext context)
    {
        Brush primary = TryFindResource("TextPrimaryBrush") as Brush ?? Brushes.White;
        Brush muted = TryFindResource("TextSecondaryBrush") as Brush ?? Brushes.LightGray;
        Brush track = TryFindResource("CardBgBrush") as Brush ?? Brushes.DarkSlateGray;
        Group("Gyroscope · °/s", 0, _state.Gyro, 16, 720);
        Group("Acceleration with gravity · g", ActualHeight / 2, _state.Accel, 8192, 2);

        void Group(string title, double top, DiagnosticAxes values, int denominator, int range)
        {
            Text(title, 0, top, 11, muted, Face);
            for (int i = 0; i < 3; i++)
            {
                double y = top + 15 + i * (ActualHeight < 160 ? 15 : 19);
                double value = (i == 0 ? values.X : i == 1 ? values.Y : values.Z) / (double)denominator;
                Text(AxisNames[i], 0, y, 11, Axes[i], Face);
                double railWidth = Math.Max(12, ActualWidth - 89);
                double middle = 17 + railWidth / 2;
                context.DrawRoundedRectangle(track, null, new Rect(17, y + 6, railWidth, 4), 2, 2);
                if (_state.Available)
                {
                    double extent = Math.Clamp(value / range, -1, 1) * railWidth / 2;
                    context.DrawRoundedRectangle(Axes[i], null, new Rect(middle + Math.Min(extent, 0), y + 6,
                        Math.Abs(extent), 4), 2, 2);
                }
                context.DrawRectangle(muted, null, new Rect(middle - 0.5, y + 4, 1, 8));
                Text(_state.Available ? value.ToString("+0.00;-0.00;0.00", CultureInfo.InvariantCulture) : "—",
                    ActualWidth - 68, y, 11, primary, Number);
            }
        }
        void Text(string label, double x, double y, double size, Brush ink, Typeface typeface) =>
            context.DrawText(new FormattedText(label, CultureInfo.CurrentUICulture, FlowDirection.LeftToRight,
                typeface, size, ink, VisualTreeHelper.GetDpi(this).PixelsPerDip), new Point(x, y));
    }

    private static Brush ColorBrush(string hex)
    {
        var brush = (SolidColorBrush)new BrushConverter().ConvertFromInvariantString(hex)!;
        brush.Freeze();
        return brush;
    }
}
