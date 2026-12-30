using System.Text;
using HapticBridge.Core.Spatial;

internal static class WwiseGeneratedMetadataTests
{
    internal static void Run(string? actualDirectory=null)
    {
        static void Require(bool ok,string message){if(!ok)throw new Exception(message);}
        var root=Path.Combine(Path.GetTempPath(),"hb-wwise-metadata-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        try
        {
            var dir=Directory.CreateDirectory(Path.Combine(root,"GeneratedSoundBanks")).FullName;
            string project=Path.Combine(dir,"ProjectInfo.json"),header=Path.Combine(dir,"Wwise_IDs.h");
            File.WriteAllText(project,"""{"ProjectInfo":{"Project":{"Generator":"2025.1.4.9062"},"CacheRoot":"/never-read-external-path"}}""");
            File.WriteAllText(header,"namespace AK { namespace EVENTS { static const AkUniqueID TEST = 42U; /* static const AkUniqueID FAKE = 9U; */ } namespace BANKS { static const AkUniqueID BANK = 5U; }}");
            var game=new Game("test","Fixture",null,"test"){Folder=root};
            var info=WwiseGeneratedMetadata.Inspect(game);
            Require(info is {GeneratorVersion:"2025.1.4.9062",Ambiguous:false}&&info.Events.Length==1&&info.Events[0]==new WwiseGeneratedEvent(42,"TEST"),"advisory generated identity only");
            var stamp=GameBuildStamp.For("test",root);File.AppendAllText(header,"\n// metadata change");
            Require(stamp!=GameBuildStamp.For("test",root),"metadata change invalidates build");
            File.WriteAllText(header,"namespace EVENTS { static const AkUniqueID ONE = 42U; static const AkUniqueID TWO = 42U; }");
            Require(WwiseGeneratedMetadata.Inspect(game) is {Ambiguous:true,Events.Length:0},"conflicting IDs fail closed");
            Require(WwiseGeneratedMetadata.ParseGenerator(Encoding.UTF8.GetBytes("""{"ProjectInfo":{"Project":{"Generator":"2025.1.4.9062","Generator":"2024.1.1.1"}}}"""))==null,"duplicate field");
            Require(WwiseGeneratedMetadata.ParseGenerator(new byte[65537])==null,"oversized metadata");
            Console.WriteLine("PASS Wwise generated metadata bounds, build invalidation, namespace and conflict isolation");
            if(actualDirectory!=null)
            {
                var actual=new Game("actual","Stock Wwise",null,"test"){Folder=actualDirectory,ExecutablePath=Path.Combine(actualDirectory,"Mix And Mask.x86_64")};
                var stock=WwiseGeneratedMetadata.Inspect(actual);
                Require(stock is {GeneratorVersion:"2025.1.4.9062",Ambiguous:false}&&stock.Events.Any(x=>x.Name=="TEST"),"actual generated metadata");
                Console.WriteLine("PASS stock Wwise generated authoring metadata: "+stock!.GeneratorVersion+", "+string.Join(",",stock.Events.Select(x=>x.Name))+"; not live acquisition");
            }
        }
        finally{Directory.Delete(root,true);}
    }
}
