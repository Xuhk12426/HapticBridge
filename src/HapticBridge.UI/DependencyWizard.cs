using HapticBridge.Setup.PcSetup;
using F = System.Windows.Forms;

namespace HapticBridge.UI;

internal static class DependencyWizard
{
    internal static int Run()
    {
        F.Application.EnableVisualStyles();
        var service = new PcSetupService();
        using var form = new F.Form
        {
            Text = "HapticBridge  |  PC Setup", Width = 680, Height = 490,
            StartPosition = F.FormStartPosition.CenterScreen, AutoScaleMode = F.AutoScaleMode.Dpi,
            Icon = System.Drawing.Icon.ExtractAssociatedIcon(Environment.ProcessPath!)
        };
        var panel = new F.FlowLayoutPanel { Dock = F.DockStyle.Fill, AutoScroll = true,
            FlowDirection = F.FlowDirection.TopDown, WrapContents = false, Padding = new F.Padding(16) };
        form.Controls.Add(panel);
        var status = new F.Label { Width = 600, Height = 65 };
        var install = new F.Button { Text = "Approve selected and continue", AutoSize = true };
        var cancel = new F.Button { Text = "Cancel download", AutoSize = true, Enabled = false };
        var choices = new Dictionary<SetupComponent, F.CheckBox>();
        CancellationTokenSource? active = null;
        int result = 1;

        void RefreshChoices()
        {
            panel.Controls.Clear();
            choices.Clear();
            panel.Controls.Add(new F.Label { Width = 600, Height = 60,
                Text = "Select missing components or repairs. Windows may ask for administrator approval.\nApollo is unsigned. Review Windows warnings. Optional components are unnecessary for standalone play.\nPC setup does not install AI. Optional game profiling is configured separately." });
            foreach (var item in service.Inspect())
            {
                var box = new F.CheckBox { Width = 590, Height = 52,
                    Text = $"{(item.Optional ? "Optional" : "Required")}  ·  {item.Name} {item.Version}  ·  {item.Status}\n{item.Detail}",
                    Enabled = item.CanInstall || item.CanRepair, Checked = !item.Optional && item.CanInstall };
                choices.Add(item, box);
                panel.Controls.Add(box);
            }
            panel.Controls.Add(status);
            panel.Controls.Add(install);
            panel.Controls.Add(cancel);
        }

        form.FormClosing += (_, e) => { if (active != null) { active.Cancel(); e.Cancel = true; } };
        cancel.Click += (_, _) => active?.Cancel();
        install.Click += async (_, _) =>
        {
            using var source = new CancellationTokenSource();
            active = source;
            install.Enabled = false;
            status.Text = "Checking dependencies…";
            cancel.Enabled = true;
            var selected = choices.Where(x => x.Value.Checked).Select(x => x.Key).ToArray();
            foreach (var box in choices.Values) box.Enabled = false;
            var progress = new Progress<string>(s => { if (active == source) status.Text = s; });
            try
            {
                foreach (var item in selected)
                    await service.InstallAsync([item.Id], progress, source.Token, item.CanRepair);
                var items = service.Inspect();
                if (items.Any(i => i.State == ComponentState.RestartRequired))
                    result = 3010;
                else if (items.Any(i => !i.Optional && i.State != ComponentState.Compatible))
                    throw new InvalidOperationException("Required components need attention. Select eligible repairs or close and review PC Setup.");
                else result = 0;
            }
            catch (Exception ex)
            {
                status.Text = ex is OperationCanceledException or System.ComponentModel.Win32Exception { NativeErrorCode: 1223 }
                    ? "Canceled. Select components to retry." : ex.Message + " Check network, disk space and open programs. Retry or close.";
                RefreshChoices();
                return;
            }
            finally { active = null; install.Enabled = true; cancel.Enabled = false; }
            form.Close();
        };
        RefreshChoices();
        if (choices.Keys.All(i => i.Optional || i.State == ComponentState.Compatible))
            install.Text = "Continue with selected options";
        F.Application.Run(form);
        return result;
    }
}
