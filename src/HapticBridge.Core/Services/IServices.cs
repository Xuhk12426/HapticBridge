using HapticBridge.Core.Models;

namespace HapticBridge.Core.Services;

public interface IAudioEndpointService
{
    IReadOnlyList<AudioEndpointModel> GetAllRenderEndpoints();
    IReadOnlyList<AudioEndpointModel> GetPhysicalPlaybackEndpoints();
    (float Level, bool IsMuted)? SetPhysicalPlaybackVolume(string endpointId, int volumePercent);
    AudioEndpointModel? GetDefaultPlaybackEndpoint();
    AudioEndpointModel? GetVirtualDualSenseEndpoint();
    bool SetDefaultEndpoint(string endpointId);
}

public interface IControllerDetectionService
{
    ControllerDetectionResult DetectControllers();
}

public interface IConfigurationBackupService
{
    string CreateBackup(string componentName, string sourceFilePath);
    bool RestoreBackup(string backupFilePath, string targetDestinationPath);
    IReadOnlyList<string> ListBackups(string componentName);
}

public interface IUpdateApprovalService
{
    bool CanUpdate(string componentName);
    Task<bool> RequestUpdateApprovalAsync(UpdateProposal proposal);
}
