// Metadata-only proof. Does not load/execute the assembly or patch runtime.
// No method descriptors or categories are supplied to the profiler.
using Mono.Cecil;
using Mono.Cecil.Cil;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;
using System.Text.Json;
if(args.Length<3)throw new ArgumentException("stock managed assembly, exact UnityEngine.AudioModule.dll, observed numeric MethodDef token(s)");
using var stream=File.OpenRead(args[0]);using var pe=new PEReader(stream);
using var assembly=AssemblyDefinition.ReadAssembly(args[0]);
var module=assembly.MainModule;
var rows=new List<object>();
using var targetStream=File.OpenRead(args[1]);using var targetPe=new PEReader(targetStream);
using var targetAssembly=AssemblyDefinition.ReadAssembly(args[1]);
if(targetAssembly.Name.Name!="UnityEngine.AudioModule")throw new InvalidDataException("Wrong target assembly");
var targetType=targetAssembly.MainModule.GetType("UnityEngine.AudioSource")??throw new InvalidDataException("No AudioSource definition");

bool ExactTarget(MethodReference method) =>
    method.DeclaringType.FullName=="UnityEngine.AudioSource" &&
    method.DeclaringType.Scope.Name=="UnityEngine.AudioModule" &&
    method.Name=="PlayOneShot" && method.HasThis && !method.HasGenericParameters &&
    method.ReturnType.MetadataType==MetadataType.Void && method.Parameters.Count is 1 or 2 &&
    method.Parameters[0].ParameterType.FullName=="UnityEngine.AudioClip" &&
    method.Parameters[0].ParameterType.Scope.Name=="UnityEngine.AudioModule" &&
    (method.Parameters.Count==1 || method.Parameters[1].ParameterType.MetadataType==MetadataType.Single);
bool Matches(IMetadataScope scope)=>scope is AssemblyNameReference reference && reference.FullName==targetAssembly.Name.FullName;
bool ScopeMatches(MethodReference method) => Matches(method.DeclaringType.Scope) && Matches(method.Parameters[0].ParameterType.Scope);
var targetDefinitions=targetType.Methods.Where(m=>m.Name=="PlayOneShot" && !m.IsStatic && m.Parameters.Count is 1 or 2 && m.Parameters[0].ParameterType.FullName=="UnityEngine.AudioClip" && (m.Parameters.Count==1||m.Parameters[1].ParameterType.MetadataType==MetadataType.Single)).ToArray();
if(targetDefinitions.Length!=2 || targetDefinitions.Any(m=>!m.HasBody))throw new InvalidDataException("Unexpected target definitions");
// Reference-shape negative controls; an identically named type in another
// assembly, wrong argument/return, or a static lookalike cannot be accepted.
var correctScope=module.AssemblyReferences.Single(r=>r.FullName==targetAssembly.Name.FullName);
MethodReference Shape(IMetadataScope scope, bool hasThis=true, bool wrongSecond=false, bool wrongReturn=false) {
    var t=new TypeReference("UnityEngine","AudioSource",module,scope);
    var r=new MethodReference("PlayOneShot",wrongReturn?module.TypeSystem.Int32:module.TypeSystem.Void,t){HasThis=hasThis};
    r.Parameters.Add(new ParameterDefinition(new TypeReference("UnityEngine","AudioClip",module,scope)));
    r.Parameters.Add(new ParameterDefinition(wrongSecond?module.TypeSystem.Int32:module.TypeSystem.Single));
    return r;
}
bool Admit(MethodReference r)=>ExactTarget(r)&&ScopeMatches(r);
var wrongClip=Shape(correctScope);wrongClip.Parameters[0].ParameterType=new TypeReference("UnityEngine","AudioClip",module,new AssemblyNameReference("UnityEngine.AudioModule",new Version(987,0)));
if(Admit(wrongClip) || !Admit(Shape(correctScope)) || Admit(Shape(new AssemblyNameReference("OtherAudio",new Version(1,0)))) ||
    Admit(Shape(new AssemblyNameReference("UnityEngine.AudioModule",new Version(987,0)))) ||
    Admit(Shape(correctScope,hasThis:false)) || Admit(Shape(correctScope,wrongSecond:true)) ||
    Admit(Shape(correctScope,wrongReturn:true)))
    throw new InvalidDataException("Target reference negative-control failure");
var targetRows=targetDefinitions.Select(m=>new{Token=m.MetadataToken.ToInt32(),Signature=m.FullName,
 BodySha256=Convert.ToHexString(SHA256.HashData(System.Reflection.Metadata.PEReaderExtensions.GetMethodBody(targetPe,m.RVA).GetILBytes()??[])),
 Instructions=m.Body.Instructions.Select(i=>i.ToString())}).ToArray();
foreach(var argument in args.Skip(2)){
    int token=int.Parse(argument);
    if((token&unchecked((int)0xff000000))!=0x06000000 || module.LookupToken(token) is not MethodDefinition m || !m.HasBody)
        throw new InvalidDataException("Not an existing MethodDef with body: "+token);
    byte[] il=System.Reflection.Metadata.PEReaderExtensions.GetMethodBody(pe,m.RVA).GetILBytes()??[];
    var direct=m.Body.Instructions.Where(i=>i.Operand is MethodReference mr && ExactTarget(mr) && ScopeMatches(mr) && i.OpCode.Code is Code.Call or Code.Callvirt).ToArray();
    var calls=m.Body.Instructions.Where(i=>i.OpCode.FlowControl==FlowControl.Call || i.OpCode.Code==Code.Newobj).ToArray();
    var otherCalls=calls.Except(direct).ToArray();
    var complexTransfers=m.Body.Instructions.Where(i=>i.OpCode.Code is Code.Jmp or Code.Calli or Code.Ldftn or Code.Ldvirtftn or Code.Tail or Code.Constrained).ToArray();
    // Even one direct syntactic edge does not establish exactly one execution,
    // reachable edge, nesting, exceptional control flow, actual Unity target
    // identity, or callback attribution. Reject whole-method scope if other
    // calls, branches or exception handlers could interfere. No activation.
    bool trivialScope=direct.Length==1 && otherCalls.Length==0 &&
      complexTransfers.Length==0 && m.Body.ExceptionHandlers.Count==0 &&
      !m.Body.Instructions.Any(i=>i.OpCode.FlowControl is FlowControl.Branch or FlowControl.Cond_Branch or FlowControl.Throw);
    rows.Add(new{
      Token=token,Method=m.FullName,BodySha256=Convert.ToHexString(SHA256.HashData(il)), BodyBytes=il.Length,
      ExceptionHandlers=m.Body.ExceptionHandlers.Count, OtherCalls=otherCalls.Length,
      ComplexTransfers=complexTransfers.Select(i=>new{i.Offset,Op=i.OpCode.Name}),
      DirectEdges=direct.Select(i=>new{i.Offset,Op=i.OpCode.Name,Target=((MethodReference)i.Operand).FullName,MemberRefToken=((MethodReference)i.Operand).MetadataToken.ToInt32(), ResolvedTargetMethodDef=targetDefinitions.Single(t=>t.FullName==((MethodReference)i.Operand).FullName).MetadataToken.ToInt32()}),
      TrivialWholeMethodScopeCandidate=trivialScope,
      Instructions=m.Body.Instructions.Select(i=>i.ToString()),
    });
}
Console.WriteLine(JsonSerializer.Serialize(new{AssemblySha256=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(args[0]))), Mvid=module.Mvid, MetadataOnly=true, NoActivation=true, ReferenceShapeControls=true, TargetAssemblySha256=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(args[1]))),TargetMvid=targetAssembly.MainModule.Mvid, TargetDefinitions=targetRows, Methods=rows},new JsonSerializerOptions{WriteIndented=true}));
