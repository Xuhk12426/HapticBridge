using HapticBridge.Setup.PcSetup;
using F = System.Windows.Forms;

namespace HapticBridge.UI;

internal static class DependencyWizard
{
    internal static int Run()
    {
        F.Application.EnableVisualStyles();
        var service = new PcSetupService();
        var initial = service.Inspect();
        if (initial.Any(i => i.State == ComponentState.RestartRequired)) return 3010;
        if (initial.Any(i => !i.Optional) && initial.All(i => i.Optional ||
            i.State is ComponentState.Compatible or ComponentState.Operational)) return 0;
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
            panel.Controls.Add(new F.Label { Width = 600, Height = 48,
                Text = "Required components need attention. Select a missing component or repair below.\nOptional components can be managed later in PC Setup." });
            foreach (var item in service.Inspect().Where(i => !i.Optional))
            {
                if (!item.CanInstall && !item.CanRepair)
                {
                    panel.Controls.Add(new F.Label { Width = 590, Height = 62,
                        Text = $"{item.Name}  |  {item.Status}\n{item.Detail}", UseMnemonic = false });
                    continue;
                }
                var box = new F.CheckBox { Width = 590, Height = 62, UseMnemonic = false,
                    Text = $"{(item.CanRepair ? "Repair" : "Install")} {item.Name} {item.Version}\n{item.Detail}",
                    Checked = item.CanInstall };
                box.CheckedChanged += (_, _) => install.Enabled = choices.Values.Any(x => x.Checked);
                choices.Add(item, box);
                panel.Controls.Add(box);
            }
            install.Enabled = choices.Values.Any(x => x.Checked);
            cancel.Visible = false;
            if (choices.Count == 0)
                status.Text = "No automatic repair is available. Close this window and review the component details in PC Setup.";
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
            cancel.Visible = cancel.Enabled = true;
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
                else if (items.Any(i => !i.Optional && i.State is not (ComponentState.Compatible or ComponentState.Operational)))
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
            finally { active = null; install.Enabled = choices.Values.Any(x => x.Checked); cancel.Visible = cancel.Enabled = false; }
            form.Close();
        };
        RefreshChoices();
        F.Application.Run(form);
        return result;
    }
}
