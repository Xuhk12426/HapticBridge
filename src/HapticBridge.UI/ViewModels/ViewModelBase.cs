using CommunityToolkit.Mvvm.ComponentModel;

namespace HapticBridge.UI.ViewModels;

public abstract class ViewModelBase : ObservableObject
{
    // Commands may depend on state owned by another model (e.g. controller ownership).
    private static readonly List<WeakReference<IRelayCommand>> Commands = [];
    protected static T Track<T>(T command) where T : IRelayCommand
    {
        lock (Commands) Commands.Add(new(command));
        return command;
    }

    internal static void RefreshCommands()
    {
        // Commands are shared across view models and may have live Avalonia button subscribers.
        if (Avalonia.Application.Current is not null && !Avalonia.Threading.Dispatcher.UIThread.CheckAccess())
        {
            Avalonia.Threading.Dispatcher.UIThread.Post(RefreshCommands);
            return;
        }
        IRelayCommand[] live;
        lock (Commands)
        {
            Commands.RemoveAll(c => !c.TryGetTarget(out _));
            live = Commands.Select(c => c.TryGetTarget(out var cmd) ? cmd : null).OfType<IRelayCommand>().ToArray();
        }
        foreach (var command in live) command.NotifyCanExecuteChanged();
    }
}
