namespace HapticBridge.Setup.Updates;

/// <summary>Semantic version parsing and ordering for release tags and installed versions.</summary>
public sealed class UpdateVersion : IComparable<UpdateVersion>
{
    public int Major { get; }
    public int Minor { get; }
    public int Patch { get; }
    public IReadOnlyList<string> Pre { get; }

    private UpdateVersion(int major, int minor, int patch, IReadOnlyList<string> pre)
    {
        Major = major; Minor = minor; Patch = patch; Pre = pre;
    }

    /// <summary>Parses "X.Y.Z" with an optional dot-separated prerelease tail, tolerating a leading "v". Returns null when malformed.</summary>
    public static UpdateVersion? Parse(string? text)
    {
        if (text == null) return null;
        string value = text.Trim();
        if (value.Length > 0 && (value[0] == 'v' || value[0] == 'V')) value = value.Substring(1);
        int dash = value.IndexOf('-');
        string core = dash < 0 ? value : value.Substring(0, dash);
        string[] parts = core.Split('.');
        if (parts.Length != 3) return null;
        int[] numbers = new int[3];
        for (int index = 0; index < 3; index++)
        {
            if (parts[index].Length == 0 || parts[index].Length > 9) return null;
            int number = 0;
            foreach (char digit in parts[index])
            {
                if (digit < '0' || digit > '9') return null;
                number = number * 10 + (digit - '0');
            }
            numbers[index] = number;
        }
        List<string> pre = new List<string>();
        if (dash >= 0)
        {
            string tail = value.Substring(dash + 1);
            if (tail.Length == 0) return null;
            foreach (string identifier in tail.Split('.'))
            {
                if (identifier.Length == 0) return null;
                foreach (char character in identifier)
                {
                    bool allowed = (character >= '0' && character <= '9') ||
                        (character >= 'a' && character <= 'z') || (character >= 'A' && character <= 'Z');
                    if (!allowed) return null;
                }
                pre.Add(identifier);
            }
        }
        return new UpdateVersion(numbers[0], numbers[1], numbers[2], pre);
    }

    /// <summary>The same version without its prerelease tail, used for stable-channel ordering.</summary>
    public UpdateVersion WithoutPrerelease() =>
        Pre.Count == 0 ? this : new UpdateVersion(Major, Minor, Patch, Array.Empty<string>());

    public string CoreString() => $"{Major}.{Minor}.{Patch}";

    public int CompareTo(UpdateVersion? other)
    {
        if (other == null) return 1;
        if (Major != other.Major) return Major < other.Major ? -1 : 1;
        if (Minor != other.Minor) return Minor < other.Minor ? -1 : 1;
        if (Patch != other.Patch) return Patch < other.Patch ? -1 : 1;
        if (Pre.Count == 0 && other.Pre.Count == 0) return 0;
        if (Pre.Count == 0) return 1;
        if (other.Pre.Count == 0) return -1;
        int shared = Math.Min(Pre.Count, other.Pre.Count);
        for (int index = 0; index < shared; index++)
        {
            int result = CompareIdentifier(Pre[index], other.Pre[index]);
            if (result != 0) return result;
        }
        if (Pre.Count < other.Pre.Count) return -1;
        return Pre.Count > other.Pre.Count ? 1 : 0;
    }

    private static int CompareIdentifier(string left, string right)
    {
        bool leftNumeric = IsNumeric(left);
        bool rightNumeric = IsNumeric(right);
        if (leftNumeric && rightNumeric)
        {
            string leftDigits = StripZeros(left);
            string rightDigits = StripZeros(right);
            if (leftDigits.Length != rightDigits.Length) return leftDigits.Length < rightDigits.Length ? -1 : 1;
            return string.CompareOrdinal(leftDigits, rightDigits);
        }
        if (leftNumeric) return -1;
        if (rightNumeric) return 1;
        return string.CompareOrdinal(left, right);
    }

    private static bool IsNumeric(string value)
    {
        foreach (char character in value)
            if (character < '0' || character > '9') return false;
        return true;
    }

    private static string StripZeros(string value)
    {
        int start = 0;
        while (start < value.Length - 1 && value[start] == '0') start++;
        return value.Substring(start);
    }

    public override string ToString()
    {
        string text = CoreString();
        if (Pre.Count > 0) text += "-" + string.Join(".", Pre);
        return text;
    }
}
