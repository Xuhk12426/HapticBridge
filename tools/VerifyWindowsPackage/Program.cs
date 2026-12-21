using HapticBridge.Setup.Updates;

if (args is ["--required-binaries"])
{
    foreach (string binary in UpdateSignature.RequiredBinaries) Console.WriteLine(binary);
    return 0;
}
if (args is ["--installer", string path])
    return UpdateSignature.IsTrusted(Path.GetFullPath(path)) ? 0 : 1;

if (args.Length != 1)
{
    Console.Error.WriteLine("Supply the extracted package directory.");
    return 2;
}
var result = UpdateInstaller.ValidatePackage(Path.GetFullPath(args[0]));
Console.WriteLine(result.Ok ? "Windows package signature and integrity verified." : result.Reason);
return result.Ok ? 0 : 1;
