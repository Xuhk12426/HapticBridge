// Test-only read-only metadata reference for independently labelled stock
// gameplay panels. Never provide this as expected labels to the profiler.
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Text.Json;
using System.Security.Cryptography;
if(args.Length!=2||args[1].Length>128)throw new ArgumentException("Original immutable managed assembly and exact enum type name");
using var file=File.OpenRead(args[0]);using var pe=new PEReader(file);var reader=pe.GetMetadataReader();
var types=reader.TypeDefinitions.Select(h=>reader.GetTypeDefinition(h)).Where(t=>reader.GetString(t.Name)==args[1]).ToArray();
if(types.Length!=1)throw new InvalidDataException("Unique requested enum not available");
var result=new List<object>();foreach(var handle in types[0].GetFields()){
 var field=reader.GetFieldDefinition(handle);var c=field.GetDefaultValue();if(c.IsNil)continue;
 var constant=reader.GetConstant(c);if(constant.TypeCode!=ConstantTypeCode.Int32)throw new InvalidDataException("Unexpected enum width");
 result.Add(new{Id=reader.GetBlobReader(constant.Value).ReadInt32(),Name=reader.GetString(field.Name)});
}
Console.WriteLine(JsonSerializer.Serialize(new{AssemblySHA=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(args[0]))),Type=reader.GetString(types[0].Namespace)+"."+args[1],Entries=result},new JsonSerializerOptions{WriteIndented=true}));
