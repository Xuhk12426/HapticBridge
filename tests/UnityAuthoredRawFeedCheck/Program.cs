using HapticBridge.Core.Spatial;
using System.Text.Json;
foreach(var path in args){
 var live=new HashSet<long>();var starts=new HashSet<long>();var stops=new HashSet<long>();var ids=new HashSet<string>();int positive=0,positioned=0,peak=0;long previous=0;bool epoch=false;
 foreach(var l in File.ReadLines(path)){
 if(l=="{\"HapticBridgeEpoch\":1}"&&!epoch&&previous==0){epoch=true;continue;}
 if(!epoch||!AuthorizedEventFeed.TryDecodePacket(l,EventAdapter.Generic,0,out var e,out long seq)||seq!=++previous||e.Category!=Sound.Unknown||e.Discovery==null||e.Discovery.SourceHint?.Contains("Authored clip slot")==true)throw new InvalidDataException($"Rejected raw packet {previous}");
 if(e.Phase==Phase.Start){live.Add(e.Instance);starts.Add(e.Instance);}else if(!live.Contains(e.Instance))throw new InvalidDataException("Missing start");
 if(e.Phase==Phase.Stop){live.Remove(e.Instance);stops.Add(e.Instance);}
 if(e.Level>0){if(e.Spectrum==null)throw new InvalidDataException("Missing spectrum");positive++;ids.Add(e.Id);if(e.Position!=null)positioned++;}
 peak=Math.Max(peak,live.Count);
 }
 if(!epoch||positive==0||live.Count!=0||!starts.SetEquals(stops))throw new InvalidDataException("No genuine complete measured lifecycle");
 Console.WriteLine(JsonSerializer.Serialize(new{Records=previous,Positive=positive,Positioned=positioned,PositiveIds=ids.Count,Instances=starts.Count,Closed=stops.Count,PeakConcurrent=peak,Open=live.Count,Accepted=true,SemanticMetadataFed=false,Qualification="Raw packet decoding only, not production activation"}));
}
