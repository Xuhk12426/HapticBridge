using System.Windows.Media;

namespace HapticBridge.UI.Views;

/// <summary>Original bundled illustrations, selected only from physical device metadata.</summary>
internal static class PhysicalControllerArtwork
{
    private static readonly Brush Shell = BrushFrom("#232B37");
    private static readonly Brush Outline = BrushFrom("#8EA1B9");
    private static readonly Brush Controls = BrushFrom("#B9C8D9");
    private static readonly Brush Interior = BrushFrom("#101721");
    private static readonly DrawingImage Generic = DrawGeneric(Outline);
    private static readonly DrawingImage Disconnected = DrawGeneric(BrushFrom("#64758A"));

    // A model illustration identifies the USB device, independent of playback approval.
    private static readonly IReadOnlyDictionary<(ushort Vendor, ushort Product), DrawingImage> Models =
        new Dictionary<(ushort Vendor, ushort Product), DrawingImage>
        {
            [(0x1532, 0x0717)] = DrawKishiV2Pro(),
            [(0x1532, 0x071a)] = DrawSplitGrips(58),
            [(0x1532, 0x0724)] = DrawSplitGrips(58),
            [(0x1532, 0x0727)] = DrawSplitGrips(90),
            [(0x1532, 0x0729)] = DrawSplitGrips(90)
        };

    public static DrawingImage Resolve(bool present, ushort? vendor, ushort? product)
    {
        if (!present) return Disconnected;
        return vendor is { } vid && product is { } pid && Models.TryGetValue((vid, pid), out var artwork)
            ? artwork : Generic;
    }

    private static DrawingImage DrawSplitGrips(int span)
    {
        var drawing = new DrawingGroup();
        int right = 39 + span;
        Add(drawing, $"M30,10 H{right+9} V46 H30 Z", Interior, Outline);
        Add(drawing, "M39,8 H19 Q2,8 2,38 L4,53 Q8,64 18,58 L28,48 H39 Z", Shell, Outline);
        Add(drawing, $"M{right},8 h20 q17,0 17,30 l-2,15 q-4,11 -14,5 l-10,-10 h-11 Z", Shell, Outline);
        Stick(drawing, 16, 21);
        Stick(drawing, right + 15, 38);
        Add(drawing, "M20,31 h5 v5 h5 v5 h-5 v5 h-5 v-5 h-5 v-5 h5 Z", Controls);
        foreach (var (x, y) in new[] { (20, 15), (26, 21), (14, 21), (20, 27) })
            Dot(drawing, right + x, y, 2.2, Controls);
        return Finish(drawing);
    }

    private static DrawingImage DrawKishiV2Pro()
    {
        // RZ06-0458 has split vertical grips, an expandable bridge, and offset sticks.
        var drawing = new DrawingGroup();
        Add(drawing, "M34,15 H99 V42 H34 Z", Interior, Outline);
        Add(drawing, "M34,12 H29 V5 H12 Q5,5 4,14 L3,42 Q3,52 12,54 H31 Q39,53 39,43 V20 Q39,14 34,12 Z", Shell, Outline);
        Add(drawing, "M100,12 H105 V5 H122 Q129,5 130,14 L131,42 Q131,52 122,54 H103 Q95,53 95,43 V20 Q95,14 100,12 Z", Shell, Outline);
        Add(drawing, "M42,34 H53 V37 H42 Z M81,32 H90 V35 H81 Z M107,47 H110", Controls, Controls);
        Stick(drawing, 18, 18);
        Stick(drawing, 113, 38);
        Add(drawing, "M16,31 H21 V36 H26 V41 H21 V46 H16 V41 H11 V36 H16 Z", Controls, Interior);
        foreach (var (x, y) in new[] { (113, 11), (119, 17), (107, 17), (113, 23) })
            Dot(drawing, x, y, 2.3, Controls);
        Dot(drawing, 31, 20, 1.4, Controls);
        Dot(drawing, 32, 45, 1.4, Controls);
        Dot(drawing, 101, 23, 1.4, Controls);
        Dot(drawing, 102, 46, 1.4, BrushFrom("#8AB997"));
        return Finish(drawing);
    }

    private static DrawingImage DrawGeneric(Brush outline)
    {
        var drawing = new DrawingGroup();
        Add(drawing, "M35,8 H98 Q113,8 119,22 L126,42 Q131,56 119,57 Q110,58 99,45 H34 Q23,58 14,57 Q2,56 7,42 L14,22 Q20,8 35,8 Z", Shell, outline);
        Add(drawing, "M34,16 H41 V23 H48 V29 H41 V36 H34 V29 H27 V23 H34 Z", outline);
        foreach (var (x, y) in new[] { (96, 17), (103, 24), (89, 24), (96, 31) })
            Dot(drawing, x, y, 2.5, outline);
        Dot(drawing, 54, 35, 5, outline);
        Dot(drawing, 79, 35, 5, outline);
        return Finish(drawing);
    }

    private static Brush BrushFrom(string color)
    {
        var brush = new SolidColorBrush((Color)ColorConverter.ConvertFromString(color));
        brush.Freeze();
        return brush;
    }

    private static void Add(DrawingGroup group, string path, Brush fill, Brush? stroke = null)
    {
        group.Children.Add(new GeometryDrawing(fill, stroke is null ? null : new Pen(stroke, 1.3),
            Geometry.Parse(path)));
    }

    private static void Stick(DrawingGroup group, int x, int y)
    {
        Dot(group, x, y, 7.3, Outline);
        Dot(group, x, y, 5.6, Interior);
        Dot(group, x, y, 4.3, Outline);
    }

    private static void Dot(DrawingGroup group, int x, int y, double radius, Brush fill)
    {
        group.Children.Add(new GeometryDrawing(fill, null,
            new EllipseGeometry(new System.Windows.Point(x, y), radius, radius)));
    }

    private static DrawingImage Finish(DrawingGroup drawing)
    {
        var artwork = new DrawingImage(drawing);
        artwork.Freeze();
        return artwork;
    }
}
