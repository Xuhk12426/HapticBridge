using System.Reflection.PortableExecutable;
using System.Reflection.Metadata;
using System.Text;

namespace HapticBridge.Core.Spatial;

public enum BepInExManagerLifetimeSetting { Unavailable, DefaultDisabled, Disabled, Enabled }

// Advisory only, not an activation gate. The manager lifetime option affects
// every BepInEx plugin in the game. Never silently edit a user's loader config.
public static class BepInExManagerLifetime
{
    private const int MaxConfig=64*1024,MaxLoader=2*1024*1024;
    private static readonly Version VerifiedVersion=new(5,4,23,6);

    public static BepInExManagerLifetimeSetting Inspect(Game game)
    {
        if(game.Folder==null)return BepInExManagerLifetimeSetting.Unavailable;
        try
        {
            using(var dll=Files.OpenScopedRead(game.Folder,Path.Combine(game.Folder,"BepInEx","core","BepInEx.dll")))
            {
                if(dll.Length is <1 or >MaxLoader)return BepInExManagerLifetimeSetting.Unavailable;
                using var pe=new PEReader(dll);
                if(!pe.HasMetadata)return BepInExManagerLifetimeSetting.Unavailable;
                var reader=pe.GetMetadataReader();
                if(!reader.IsAssembly)return BepInExManagerLifetimeSetting.Unavailable;
                var identity=reader.GetAssemblyDefinition();
                if(reader.GetString(identity.Name)!="BepInEx"||identity.Version!=VerifiedVersion)
                    return BepInExManagerLifetimeSetting.Unavailable;
            }
            return ReadConfig(game.Folder);
        }
        catch(Exception error)when(error is IOException or UnauthorizedAccessException or ArgumentException
            or InvalidDataException or BadImageFormatException or InvalidOperationException or OverflowException or PlatformNotSupportedException)
        {return BepInExManagerLifetimeSetting.Unavailable;}
    }

    internal static BepInExManagerLifetimeSetting ReadConfig(string root)
    {
        try
        {
            string path=Path.Combine(root,"BepInEx","config","BepInEx.cfg");
            using var file=Files.OpenScopedRead(root,path);
            if(file.Length is <1 or >MaxConfig)return BepInExManagerLifetimeSetting.Unavailable;
            byte[] bytes=new byte[(int)file.Length];
            file.ReadExactly(bytes);
            if(file.ReadByte()!=-1)return BepInExManagerLifetimeSetting.Unavailable;
            Files.VerifyOpenedPath(file,path);
            // Official v5.4.23.6 ConfigFile.Save uses UTF-8 without BOM. Accept
            // UTF-8 BOM too, reject ill-formed bytes/controls rather than guessing.
            string text=new UTF8Encoding(false,true).GetString(bytes);
            return Parse(text.StartsWith('\uFEFF')?text[1..]:text);
        }
        catch(Exception error)when(error is IOException or UnauthorizedAccessException or ArgumentException
            or InvalidDataException or PlatformNotSupportedException)
        {return BepInExManagerLifetimeSetting.Unavailable;}
    }

    private static bool ValidName(string name)=>name.Length>0&&name==name.Trim()&&
        !name.Any(c=>c is '=' or '\n' or '\t' or '\\' or '"' or '\'' or '[' or ']' or '\uFEFF');

    internal static BepInExManagerLifetimeSetting Parse(string text)
    {
        if(text.Length is <1 or >MaxConfig||text.Any(c=>char.IsControl(c)&&c is not ('\t' or '\r' or '\n')))
            return BepInExManagerLifetimeSetting.Unavailable;
        string section="";
        var sections=new HashSet<string>(StringComparer.Ordinal);
        var keys=new HashSet<(string,string)>();
        var result=BepInExManagerLifetimeSetting.DefaultDisabled;
        using var lines=new StringReader(text);
        while(lines.ReadLine() is {} raw)
        {
            // Match official configuration parser's whitespace, '#' comments,
            // case-sensitive section/key and first-equals split. Refuse ambiguous
            // files even where BepInEx itself might quietly choose a last value.
            string line=raw.Trim();
            if(line.Length==0||line.StartsWith('#'))continue;
            if(line.StartsWith('['))
            {
                if(!line.EndsWith(']')||line.Length<3)return BepInExManagerLifetimeSetting.Unavailable;
                section=line[1..^1];
                if(!ValidName(section)||!sections.Add(section))
                    return BepInExManagerLifetimeSetting.Unavailable;
                continue;
            }
            int split=line.IndexOf('=');
            if(split<=0||section.Length==0)return BepInExManagerLifetimeSetting.Unavailable;
            string key=line[..split].Trim(),value=line[(split+1)..].Trim();
            if(!ValidName(key)||!keys.Add((section,key)))return BepInExManagerLifetimeSetting.Unavailable;
            if(section!="Chainloader"||key!="HideManagerGameObject")continue;
            if(!bool.TryParse(value,out bool enabled))return BepInExManagerLifetimeSetting.Unavailable;
            result=enabled?BepInExManagerLifetimeSetting.Enabled:BepInExManagerLifetimeSetting.Disabled;
        }
        // Uninitialized/comment-only files don't establish known default state.
        return sections.Count==0?BepInExManagerLifetimeSetting.Unavailable:result;
    }
}
