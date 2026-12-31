using System.Buffers.Binary;
using System.Globalization;
using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;

namespace HapticBridge.Core.Spatial;

// Explicit host-approved, research-only proof pin. A format/loader relationship
// must have been independently established for these exact bytes. This is not a
// catalog of expected haptic labels, a model tool argument or runtime authority.
public sealed record ManagedReferencePin(string GameId,string Build,string AdapterFingerprint,string AssemblyRelativePath,
    string AssemblySha256,Guid ModuleVersionId,string EnumType,int EnumWrapperToken,int IntegerLoaderToken,
    string WrapperIlSha256,string LoaderIlSha256,string NamePrefix,string SourceCommit,string SourcePath,string RelationProofSha256);

// Host-provided receipt for one retained observed complete history, not the numeric name
// alone. OriginalUnreplaced must come from independently verified actual source
// acquisition. A stock executable or the same slot name cannot prove this.
public sealed record ManagedOriginalSlotReceipt(Guid CaptureId,Guid SessionId,long Instance,long Generation,string GameId,string Build,
    string AdapterFingerprint,string AssemblySha256,string StableId,string ObservedName,int SlotIndex,uint RecordId,
    bool OriginalUnreplaced,string OriginalSourceProofSha256);
public sealed record ManagedReferenceRequest(ManagedReferencePin Pin,ManagedOriginalSlotReceipt[] OriginalReceipts);

// Deliberately no semantic category, gain, certainty, content fingerprint or
// routing recommendation. This symbol does not count as a second role clue or
// a content-matched reference asset in DiscoveryEvidenceGate.
public sealed record ManagedReferenceSymbol(string StableId,string Provider,string ObservedName,string EnumType,string Member,int SlotIndex,uint RecordId,
    string AssemblySha256,Guid ModuleVersionId,string ReferenceCommit,string ReferencePath,string RelationProofSha256,string? OriginalProofSetSha256=null,
    string Scope="Advisory original managed slot symbol for retained observed histories only; not a complete lifetime, live playback-use relation, semantic class or tactile authority.");

public static class ManagedSourceReference
{
    const int MaxAssemblyBytes=64*1024*1024,MaxSources=128,MaxEnumValues=4096;
    private static bool Hex(string? s,int length)=>s!=null&&s.Length==length&&s.All(char.IsAsciiHexDigitUpper);
    private static bool SmallToken(string? s,int length)=>s!=null&&s.Length is >0&&s.Length<=length&&
        s.All(c=>char.IsAsciiLetterOrDigit(c)||c is ' ' or '_' or '.' or '-');
    private static bool Relative(string? s)=>s is {Length:>0 and <=160}&&!Path.IsPathRooted(s)&&
        s.Split('/').All(c=>c is not("." or "..")&&SmallToken(c,80));
    private static string Hash(ReadOnlySpan<byte> data)=>Convert.ToHexString(SHA256.HashData(data));
    private static int Token(byte[] b,int offset)=>BinaryPrimitives.ReadInt32LittleEndian(b.AsSpan(offset,4));
    private static bool MethodDef(int value)=>(value&unchecked((int)0xff000000))==0x06000000&&(value&0xffffff)!=0;
    // Exact, bounded direct same-receiver forwarding only. Arithmetic,
    // unsigned bank-ID conversion, indirect calls and alternate loaders fail.
    internal static bool IsEnumForwarder(byte[] il,int loader)
    {
        if(!MethodDef(loader))return false;
        if(il.Length==8&&il[0]==2&&il[1]==3&&il[2]==0x28&&il[7]==0x2a)return Token(il,3)==loader;
        return il.Length==18&&il[0]==2&&il[1]==0x28&&MethodDef(Token(il,2))&&Token(il,2)!=loader&&
            il[6]==0x2d&&il[7]==2&&il[8]==0x14&&il[9]==0x2a&&il[10]==2&&il[11]==3&&il[12]==0x28&&il[17]==0x2a&&Token(il,13)==loader;
    }
    private static bool SlotName(string name,string prefix,out int index,out uint record)
    {
        index=0;record=0;string begin=prefix+" Index ";
        if(!name.StartsWith(begin,StringComparison.Ordinal))return false;
        int split=name.IndexOf(" ID ",begin.Length,StringComparison.Ordinal);
        if(split<0||!int.TryParse(name.AsSpan(begin.Length,split-begin.Length),NumberStyles.None,CultureInfo.InvariantCulture,out index)||
            !uint.TryParse(name.AsSpan(split+4),NumberStyles.None,CultureInfo.InvariantCulture,out record))return false;
        return index>=0&&name==begin+index.ToString(CultureInfo.InvariantCulture)+" ID "+record.ToString(CultureInfo.InvariantCulture);
    }

    // Require the full pinned assembly again, not merely the bounded game
    // build stamp. The host must still provide an immutable offline snapshot;
    // these checks detect changes at the boundaries, not every possible race.
    internal static bool AssemblyMatches(Game game,ManagedReferencePin pin)
    {
        if(game.Folder==null||pin.GameId!=game.Id||pin.Build!=game.Build||
            !Relative(pin.AssemblyRelativePath)||!Hex(pin.AssemblySha256,64))return false;
        try
        {
            game.RequireCurrentBuild();
            using var file=Files.OpenScopedRead(game.Folder,Path.Combine(game.Folder,pin.AssemblyRelativePath));
            return file.Length is >0 and <=MaxAssemblyBytes&&HashStream(file)==pin.AssemblySha256;
        }
        catch(Exception e) when(e is IOException or UnauthorizedAccessException or ArgumentException or InvalidOperationException){return false;}
    }
    private static string HashStream(Stream stream)=>Convert.ToHexString(SHA256.HashData(stream));

    public static IReadOnlyDictionary<string,ManagedReferenceSymbol> Find(Game game,RuntimeSourceIdentity runtime,
        IEnumerable<EffectHistory> histories,ManagedReferenceRequest request,CancellationToken token=default)
    {
        var empty=new Dictionary<string,ManagedReferenceSymbol>(StringComparer.Ordinal);
        if(request is not {Pin:{} pin,OriginalReceipts:{Length:>0 and <=MaxSources} receipts}||runtime.Adapter!=EventAdapter.Generic||
            game.Folder==null||!runtime.Matches(game)||pin.GameId!=game.Id||pin.Build!=game.Build||pin.AdapterFingerprint!=runtime.AdapterFingerprint||
            !Hex(pin.AssemblySha256,64)||pin.ModuleVersionId==Guid.Empty||!Hex(pin.WrapperIlSha256,64)||!Hex(pin.LoaderIlSha256,64)||
            !Hex(pin.RelationProofSha256,64)||!Hex(pin.SourceCommit?.ToUpperInvariant(),40)||!Relative(pin.AssemblyRelativePath)||!Relative(pin.SourcePath)||
            !SmallToken(pin.EnumType,128)||!SmallToken(pin.NamePrefix,48)||!MethodDef(pin.EnumWrapperToken)||!MethodDef(pin.IntegerLoaderToken)||
            pin.EnumWrapperToken==pin.IntegerLoaderToken)return empty;
        try
        {
            token.ThrowIfCancellationRequested();game.RequireCurrentBuild();
            using var file=Files.OpenScopedRead(game.Folder,Path.Combine(game.Folder,pin.AssemblyRelativePath));
            if(file.Length<=0||file.Length>MaxAssemblyBytes)return empty;
            var bytes=new byte[(int)file.Length];file.ReadExactly(bytes);
            if(file.ReadByte()!=-1||Hash(bytes)!=pin.AssemblySha256)return empty;
            using var pe=new PEReader(new MemoryStream(bytes,false));if(!pe.HasMetadata)return empty;
            var reader=pe.GetMetadataReader();
            if(reader.GetGuid(reader.GetModuleDefinition().Mvid)!=pin.ModuleVersionId)return empty;
            var enumHandles=reader.TypeDefinitions.Where(h=>Name(reader,reader.GetTypeDefinition(h))==pin.EnumType).Take(2).ToArray();
            if(enumHandles.Length!=1)return empty;
            var enumHandle=enumHandles[0];var enumType=reader.GetTypeDefinition(enumHandle);
            if(!enumType.GetDeclaringType().IsNil||enumType.BaseType.Kind!=HandleKind.TypeReference||Name(reader,reader.GetTypeReference((TypeReferenceHandle)enumType.BaseType))!="System.Enum")return empty;
            var wrapper=reader.GetMethodDefinition(MetadataTokens.MethodDefinitionHandle(pin.EnumWrapperToken&0xffffff));
            var loader=reader.GetMethodDefinition(MetadataTokens.MethodDefinitionHandle(pin.IntegerLoaderToken&0xffffff));
            var types=new SignatureNames();
            var ws=wrapper.DecodeSignature(types,(object?)null);var ls=loader.DecodeSignature(types,(object?)null);
            if(wrapper.GetDeclaringType()!=loader.GetDeclaringType()||reader.GetString(wrapper.Name)!=reader.GetString(loader.Name)||
                (wrapper.Attributes&(MethodAttributes.Static|MethodAttributes.PinvokeImpl|MethodAttributes.Abstract))!=0||
                (loader.Attributes&(MethodAttributes.Static|MethodAttributes.PinvokeImpl|MethodAttributes.Abstract))!=0||
                !ws.Header.IsInstance||!ls.Header.IsInstance||ws.GenericParameterCount!=0||ls.GenericParameterCount!=0||
                ws.ParameterTypes.Length!=1||ws.ParameterTypes[0]!="def:"+pin.EnumType||ls.ParameterTypes.Length!=1||ls.ParameterTypes[0]!="Int32"||
                ws.ReturnType!=ls.ReturnType||!ws.ReturnType.EndsWith(":UnityEngine.AudioClip",StringComparison.Ordinal)||
                wrapper.RelativeVirtualAddress==0||loader.RelativeVirtualAddress==0)return empty;
            var wb=pe.GetMethodBody(wrapper.RelativeVirtualAddress);var lb=pe.GetMethodBody(loader.RelativeVirtualAddress);
            byte[]? w=wb.GetILBytes(),l=lb.GetILBytes();
            if(w==null||l==null||l.Length>65536||wb.ExceptionRegions.Length!=0||!wb.LocalSignature.IsNil||
                Hash(w)!=pin.WrapperIlSha256||Hash(l)!=pin.LoaderIlSha256||!IsEnumForwarder(w,pin.IntegerLoaderToken))return empty;
            // Loader string format and index/record domain proven independently
            // by the host and pinned by the full IL digest. Not inferred solely
            // from the existence of an enum or matching number.
            var symbols=new Dictionary<int,string>();var seen=new HashSet<int>();var aliases=new HashSet<int>();int count=0;bool scalar=false;
            foreach(var h in enumType.GetFields())
            {
                token.ThrowIfCancellationRequested();var f=reader.GetFieldDefinition(h);string field=reader.GetString(f.Name);
                if(field=="value__")
                {if(scalar||f.DecodeSignature(types,(object?)null)!="Int32")return empty;scalar=true;continue;}
                if(++count>MaxEnumValues||(f.Attributes&(FieldAttributes.Static|FieldAttributes.Literal))!=(FieldAttributes.Static|FieldAttributes.Literal))return empty;
                var constantHandle=f.GetDefaultValue();if(constantHandle.IsNil)return empty;
                var constant=reader.GetConstant(constantHandle);if(constant.TypeCode!=ConstantTypeCode.Int32)return empty;
                int value=reader.GetBlobReader(constant.Value).ReadInt32();
                if(!seen.Add(value)){aliases.Add(value);symbols.Remove(value);continue;}
                if(SmallToken(field,96))symbols[value]=field;
            }
            if(!scalar)return empty;foreach(int value in aliases)symbols.Remove(value);
            var bounded=histories.Take(MaxSources+1).ToArray();if(bounded.Length>MaxSources||bounded.Any(h=>h==null)||receipts.Any(r=>r==null)||
                receipts.Select(r=>r.CaptureId).Distinct().Count()!=receipts.Length)return empty;
            var proofs=receipts.ToDictionary(r=>r.CaptureId);string provider=AuthorizedEventFeed.Provenance(runtime.Adapter);
            var result=new Dictionary<string,ManagedReferenceSymbol>(StringComparer.Ordinal);
            foreach(var group in bounded.GroupBy(h=>h.Id,StringComparer.Ordinal))
            {
                token.ThrowIfCancellationRequested();if(DiscoveryEvidenceGate.HasMetadataConflict(group))continue;
                ManagedReferenceSymbol? symbol=null;bool valid=true;var originalProofs=new List<string>();
                foreach(var h in group)
                {
                    if(!ProgramGraph.ValidId(h.Id)||!h.Id.StartsWith("unity.",StringComparison.Ordinal)||h.Id.StartsWith("unity.session.",StringComparison.Ordinal)||
                        h.GameId!=game.Id||h.Build!=game.Build||h.Provenance!=provider||h.RuntimeAdapterFingerprint!=runtime.AdapterFingerprint||
                        h.Category!=Sound.Unknown||h.MetadataConflict||!h.Complete||h.CaptureId==Guid.Empty||h.SessionId==Guid.Empty||h.Instance<=0||
                        h.Points.Length<2||!DiscoveryEvidenceGate.HasPositiveSpectrum(h)||h.Discovery?.Name is not {} name||
                        !SlotName(name,pin.NamePrefix,out int index,out uint record)||!symbols.TryGetValue(index,out string? member)||
                        !proofs.TryGetValue(h.CaptureId,out var proof)||!proof.OriginalUnreplaced||!Hex(proof.OriginalSourceProofSha256,64)||
                        proof.SessionId!=h.SessionId||proof.Instance!=h.Instance||proof.Generation!=h.Generation||proof.GameId!=game.Id||proof.Build!=game.Build||
                        proof.AdapterFingerprint!=pin.AdapterFingerprint||proof.AssemblySha256!=pin.AssemblySha256||proof.StableId!=h.Id||proof.ObservedName!=name||
                        proof.SlotIndex!=index||proof.RecordId!=record)
                    {valid=false;break;}
                    var next=new ManagedReferenceSymbol(h.Id,provider,name,pin.EnumType,member,index,record,pin.AssemblySha256,pin.ModuleVersionId,
                        pin.SourceCommit!,pin.SourcePath,pin.RelationProofSha256);
                    if(symbol!=null&&symbol!=next){valid=false;break;}
                    symbol=next;originalProofs.Add(h.CaptureId.ToString("N")+":"+proof.OriginalSourceProofSha256);
                }
                if(valid&&symbol!=null)result[group.Key]=symbol with {OriginalProofSetSha256=Hash(System.Text.Encoding.ASCII.GetBytes(string.Join(";",originalProofs.Order(StringComparer.Ordinal))))};
            }
            // If the installation changed during the advisory job, do not
            // expose stale reference metadata. No runtime activation occurs.
            return AssemblyMatches(game,pin)?result:empty;
        }
        catch(Exception e) when(e is IOException or UnauthorizedAccessException or InvalidDataException or BadImageFormatException or ArgumentException or OverflowException or InvalidOperationException)
        {return empty;}
    }
    private static string Full(string ns,string name)=>string.IsNullOrEmpty(ns)?name:ns+"."+name;
    private static string Name(MetadataReader reader,TypeDefinition t)=>Full(reader.GetString(t.Namespace),reader.GetString(t.Name));
    private static string Name(MetadataReader reader,TypeReference t)=>Full(reader.GetString(t.Namespace),reader.GetString(t.Name));
    private sealed class SignatureNames:ISignatureTypeProvider<string,object?>
    {
        public string GetPrimitiveType(PrimitiveTypeCode type)=>type.ToString();
        public string GetTypeFromDefinition(MetadataReader r,TypeDefinitionHandle h,byte k)=>"def:"+Name(r,r.GetTypeDefinition(h));
        public string GetTypeFromReference(MetadataReader r,TypeReferenceHandle h,byte k)
        {
            var t=r.GetTypeReference(h);
            return t.ResolutionScope.Kind==HandleKind.AssemblyReference?
                "ref:"+r.GetString(r.GetAssemblyReference((AssemblyReferenceHandle)t.ResolutionScope).Name)+":"+Name(r,t):"unsupported";
        }
        public string GetTypeFromSpecification(MetadataReader r,object? c,TypeSpecificationHandle h,byte k)=>"unsupported";
        public string GetArrayType(string e,ArrayShape s)=>"unsupported";
        public string GetByReferenceType(string e)=>"unsupported";
        public string GetFunctionPointerType(MethodSignature<string> signature)=>"unsupported";
        public string GetGenericInstantiation(string g,System.Collections.Immutable.ImmutableArray<string> a)=>"unsupported";
        public string GetGenericMethodParameter(object? c,int i)=>"unsupported";
        public string GetGenericTypeParameter(object? c,int i)=>"unsupported";
        public string GetModifiedType(string m,string u,bool required)=>"unsupported";
        public string GetPinnedType(string e)=>"unsupported";
        public string GetPointerType(string e)=>"unsupported";
        public string GetSZArrayType(string e)=>"unsupported";
    }
}
