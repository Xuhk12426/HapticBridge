using System.Windows;
using System.Windows.Media;
using System.Xml;
using System.Xml.Linq;
using HapticBridge.Integrations.VIIPER;
using HapticBridge.UI.ViewModels;

namespace HapticBridge.UI.Views;

public sealed class DualSenseDrawing : FrameworkElement
{
    private static readonly Brush Shell = ColorBrush("#DCE5F2");
    private static readonly Brush ShellEdge = ColorBrush("#8397B4");
    private static readonly Brush Dark = ColorBrush("#27354C");
    private static readonly Brush Shadow = ColorBrush("#101726");
    private static readonly Brush Control = ColorBrush("#415575");
    private static readonly Brush Muted = ColorBrush("#7690AE");
    private static readonly Brush Light = ColorBrush("#E9F2FF");
    private static readonly Brush SecondFinger = ColorBrush("#8DE2D4");
    private static readonly Pen Border = Stroke(ShellEdge, 4);
    private static readonly Pen Detail = Stroke(Muted, 3);
    private static readonly Pen Glyph = Stroke(Light, 4);
    private readonly TouchSegment[] _trail = new TouchSegment[ControllerTestDisplayState.TrailCapacity];
    private readonly ControllerArt _art = ControllerArt.Shared;
    private ControllerTestFrame _frame = new(DualSenseDiagnosticReport.Neutral, ControllerTestSource.None, 0, 0, 0);
    private const double RippleSeconds = .24;
    private static readonly long RippleLifetime = (long)(System.Diagnostics.Stopwatch.Frequency * RippleSeconds);
    private readonly long[] _down = new long[2];
    private readonly DiagnosticTouch[] _origins = new DiagnosticTouch[2];
    private long _now, _clickAt;

    internal void Display(ControllerTestDisplayState source, long now)
    {
        var next = source.Sample(now, _trail);
        bool redraw = next != _frame || next.Segments > 0;
        if (next.Source != _frame.Source || next.Source == ControllerTestSource.None)
        {
            Array.Clear(_down);
            _clickAt = 0;
        }
        if (next.Source != ControllerTestSource.None)
        {
            TrackDown(0, _frame.Report.First, next.Report.First);
            TrackDown(1, _frame.Report.Second, next.Report.Second);
            if ((next.Pressed & 0x20000) != 0) _clickAt = now;
            if (_clickAt != 0)
            {
                redraw = true;
                if (now - _clickAt >= RippleLifetime) _clickAt = 0;
            }
        }
        _frame = next;
        void TrackDown(int slot, DiagnosticTouch previous, DiagnosticTouch current)
        {
            if (!current.Active) { _down[slot] = 0; return; }
            if (next.Source != _frame.Source || !previous.Active || previous.Id != current.Id)
            {
                _down[slot] = now;
                _origins[slot] = current;
            }
            if (_down[slot] != 0 && now - _down[slot] <= RippleLifetime)
                redraw = true;
            else if (_down[slot] != 0)
            {
                _down[slot] = 0;
                redraw = true;
            }
        }
        _now = now;
        if (redraw) InvalidateVisual();
    }

    internal ControllerTestFrame Frame => _frame;

    protected override void OnRender(DrawingContext d)
    {
        base.OnRender(d);
        double scale = Math.Min(ActualWidth / 1117, ActualHeight / 892);
        if (scale <= 0) return;
        d.PushTransform(new TranslateTransform((ActualWidth - 1117 * scale) / 2, (ActualHeight - 892 * scale) / 2));
        d.PushTransform(new ScaleTransform(scale, scale));
        var accent = TryFindResource("AccentBrush") as Brush ?? Brushes.DodgerBlue;
        var accentEdge = Stroke(accent, 8);
        // Quantize width, leaving the opacity continuous without allocating a pen per segment.
        Pen[] firstTrail = [Stroke(accent, 2), Stroke(accent, 3.5), Stroke(accent, 5)];
        Pen[] secondTrail = [Stroke(SecondFinger, 2), Stroke(SecondFinger, 3.5), Stroke(SecondFinger, 5)];
        var state = _frame.Report;

        Fill("border1", null, Border);
        Fill("border2", null, Border);
        Fill("border3", null, Border);
        Trigger("l2", state.LeftTrigger);
        Trigger("r2", state.RightTrigger);
        Fill("left-hat", Shell, Border);
        Fill("right-hat", Shell, Border);
        Key("l1", 0x100); Key("r1", 0x200);
        Key("create", 0x1000); Key("options", 0x2000);
        Fill("create-icon", null, Stroke(Dark, 4)); Fill("options-icon", null, Stroke(Dark, 4));
        Direction("dpad-up", 1); Direction("dpad-right", 2);
        Direction("dpad-down", 4); Direction("dpad-left", 8);
        Key("triangle", 0x80); Key("circle", 0x40);
        Key("cross", 0x20); Key("rect", 0x10);
        foreach (Geometry symbol in _art.Symbols) d.DrawGeometry(null, Glyph, symbol);
        Key("ps", 0x10000);
        Fill("mute", IsPressed(0x40000) ? accent : ShellEdge, null);
        Stick("l3", "l3-border", state.LeftX, state.LeftY, 0x4000);
        Stick("r3", "r3-border", state.RightX, state.RightY, 0x8000);

        Geometry pad = _art["touchpad"];
        Rect padBounds = pad.Bounds;
        Fill("touchpad", Shadow, Border);
        if (_clickAt != 0)
        {
            d.PushOpacity(Math.Clamp(1 - (_now - _clickAt) / (double)RippleLifetime, 0, 1));
            d.DrawGeometry(null, accentEdge, pad);
            d.Pop();
        }
        d.PushClip(pad);
        for (int i = 0; i < _frame.Segments; i++)
        {
            var mark = _trail[i];
            double opacity = Math.Clamp(1 - (_now - mark.At) / (double)ControllerTestDisplayState.TrailLifetime, 0, 1);
            d.PushOpacity(opacity);
            Pen[] pens = mark.Slot == 0 ? firstTrail : secondTrail;
            d.DrawLine(pens[Math.Min(2, (int)(opacity * 3))], Position(mark.From), Position(mark.To));
            d.Pop();
        }
        Contact(0, state.First, accent);
        Contact(1, state.Second, SecondFinger);
        d.Pop(); d.Pop(); d.Pop();

        bool IsPressed(uint mask) => (_frame.Pressed & mask) != 0;
        void Fill(string id, Brush? brush, Pen? line) => d.DrawGeometry(brush, line, _art[id]);
        void Key(string id, uint mask) => Fill(id, IsPressed(mask) ? accent : Control, Detail);
        void Direction(string id, byte mask) => Fill(id, (_frame.Directions & mask) != 0 ? accent : Control, Detail);
        void Trigger(string id, byte value)
        {
            Geometry geometry = _art[id];
            Rect b = geometry.Bounds;
            d.DrawGeometry(Dark, Border, geometry);
            if (value == 0) return;
            d.PushClip(geometry);
            double fill = b.Height * value / 255.0;
            d.DrawRectangle(accent, null, new Rect(b.Left, b.Bottom - fill, b.Width, fill));
            d.Pop();
        }
        void Stick(string cap, string ring, byte x, byte y, uint click)
        {
            Fill(ring, Shadow, Detail);
            Rect b = _art[cap].Bounds;
            d.DrawEllipse(Muted, null, new Point(b.Left + b.Width / 2, b.Top + b.Height / 2), 5, 5);
            d.PushTransform(new TranslateTransform(AxisOffset(x), AxisOffset(y)));
            Fill(cap, IsPressed(click) ? accent : Control, Detail);
            d.Pop();
        }
        Point Position(DiagnosticTouch touch) => new(padBounds.Left + 14 + touch.X / 1919.0 * (padBounds.Width - 28),
            padBounds.Top + 14 + touch.Y / 1079.0 * (padBounds.Height - 28));
        void Contact(int slot, DiagnosticTouch touch, Brush color)
        {
            if (!touch.Active) return;
            Point position = Position(touch);
            if (_down[slot] != 0)
            {
                double progress = Math.Clamp((_now - _down[slot]) / (double)RippleLifetime, 0, 1);
                double radius = 12 + 30 * progress;
                d.PushOpacity(.7 * (1 - progress));
                d.DrawEllipse(null, Stroke(color, 3), Position(_origins[slot]), radius, radius);
                d.Pop();
            }
            d.PushOpacity(.20);
            d.DrawEllipse(color, null, position, 19, 19);
            d.Pop();
            d.DrawEllipse(color, null, position, 8, 8);
        }
    }

    // Map the full square of report values into the circular ring without changing its axis ratios.
    private static double AxisOffset(byte value) => (value - 128) * (value >= 128 ? 21.2 / 127 : 21.2 / 128);

    private static Brush ColorBrush(string hex)
    {
        var brush = (SolidColorBrush)new BrushConverter().ConvertFromInvariantString(hex)!;
        brush.Freeze();
        return brush;
    }

    private static Pen Stroke(Brush brush, double size)
    {
        var pen = new Pen(brush, size) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round };
        if (pen.CanFreeze) pen.Freeze();
        return pen;
    }

    // Load the checked-in, attributed SVG once. Its geometry is drawn by WPF and its
    // styles are supplied by this view. External resources and DTD resolution are disabled.
    private sealed class ControllerArt
    {
        internal static readonly ControllerArt Shared = new();
        private readonly Dictionary<string, Geometry> _parts = new();
        internal readonly List<Geometry> Symbols = [];
        internal Geometry this[string id] => _parts[id];

        private ControllerArt()
        {
            var resource = Application.GetResourceStream(new Uri("/HapticBridge;component/Assets/DualSense.svg", UriKind.Relative))!;
            using var stream = resource.Stream;
            using var reader = XmlReader.Create(stream, new XmlReaderSettings { DtdProcessing = DtdProcessing.Ignore, XmlResolver = null });
            var model = XElement.Load(reader);
            foreach (XElement element in model.Descendants())
            {
                string? id = (string?)element.Attribute("id");
                if (id is null || id is "t1" or "t2")
                {
                    if (id is null && element.Parent == model && Parse(element) is { } symbol) Symbols.Add(symbol);
                    continue;
                }
                if (Parse(element) is { } geometry) _parts.Add(id, geometry);
            }
        }

        private static Geometry? Parse(XElement element)
        {
            Geometry? result = element.Name.LocalName switch
            {
                "path" => Geometry.Parse((string)element.Attribute("d")!),
                "circle" => new EllipseGeometry(new Point(Value("cx"), Value("cy")), Value("r"), Value("r")),
                "rect" => new RectangleGeometry(new Rect(Value("x"), Value("y"), Value("width"), Value("height"))),
                "g" => new GeometryGroup { FillRule = FillRule.Nonzero,
                    Children = new GeometryCollection(element.Elements().Select(Parse).OfType<Geometry>()) },
                _ => null
            };
            result?.Freeze();
            return result;
            double Value(string key) => (double)element.Attribute(key)!;
        }
    }
}
