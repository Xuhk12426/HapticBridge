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
            Text = "HapticBridge  |  PC Setup", Width = 680, Height = 540,
            MinimumSize = new System.Drawing.Size(550, 400),
            StartPosition = F.FormStartPosition.CenterScreen, AutoScaleMode = F.AutoScaleMode.Dpi,
            Icon = System.Drawing.Icon.ExtractAssociatedIcon(Environment.ProcessPath!)
        };
        var panel = new F.FlowLayoutPanel { Dock = F.DockStyle.Fill, AutoScroll = true,
            FlowDirection = F.FlowDirection.TopDown, WrapContents = false, Padding = new F.Padding(16) };
        form.Controls.Add(panel);
        var status = new F.Label { Width = 600, Height = 65 };
        var install = new F.Button { Text = "Approve selected and continue", AutoSize = true };
        var cancel = new F.Button { Text = "Cancel download", AutoSize = true, Enabled = false };
        // Keep the actionable exit/approval footer available while scrolling the
        // detected components. The workflow selector remains the first item.
        var footer = new F.FlowLayoutPanel { Dock = F.DockStyle.Bottom, AutoSize = true,
            FlowDirection = F.FlowDirection.TopDown, WrapContents = false, Padding = new F.Padding(16, 0, 16, 12) };
        var footerActions = new F.FlowLayoutPanel { AutoSize = true, WrapContents = false };
        footerActions.Controls.Add(install); footerActions.Controls.Add(cancel);
        footer.Controls.Add(status); footer.Controls.Add(footerActions);
        form.Controls.Add(footer);
        var choices = new Dictionary<SetupComponent, F.CheckBox>();
        var workflowChoice = new F.ComboBox { Width = 590, DropDownStyle = F.ComboBoxStyle.DropDownList };
        workflowChoice.Items.AddRange(new object[] { "Virtual DualSense / phone controller", "Local or direct nonvirtual haptics" });
        workflowChoice.SelectedIndex = 0; // preserve existing default
        PcSetupWorkflow Workflow() => workflowChoice.SelectedIndex == 1 ? PcSetupWorkflow.LocalOrDirect : PcSetupWorkflow.VirtualDualSense;
        CancellationTokenSource? active = null;
        int result = 1;

        void RefreshChoices()
        {
            // Rebuild only temporary controls. Keep the actual choice and action
            // controls; switching workflow clears the prior checkboxes rather than
            // carrying auto-selected virtual packages into a nonvirtual setup.
            var old = panel.Controls.Cast<F.Control>().ToArray();
            panel.Controls.Clear();
            foreach (var control in old)
                if (control != workflowChoice) control.Dispose();
            choices.Clear();
            panel.Controls.Add(new F.Label { Width = 600, Height = 24, Text = "Choose your intended controller workflow:" });
            panel.Controls.Add(workflowChoice);
            panel.Controls.Add(new F.Label { Width = 600, Height = 82,
                Text = "Virtual DualSense requires VIIPER and USB/IP. Local/direct haptics do not require them just for vibration; game and controller compatibility are checked separately.\nSelect any additional components you want. Windows may request administrator approval. Apollo is unsigned. PC setup does not install AI." });
            foreach (var item in service.Inspect())
            {
                var box = new F.CheckBox { Width = 590, Height = 52,
                    Text = $"{PcSetupWorkflowPolicy.RequirementLabel(item)}  ·  {item.Name} {item.Version}  ·  {item.Status}\n{item.Detail}",
                    Enabled = item.CanInstall || item.CanRepair, Checked = PcSetupWorkflowPolicy.DefaultSelected(Workflow(), item) };
                choices.Add(item, box);
                panel.Controls.Add(box);
                box.CheckedChanged += (_, _) => UpdateAction();
            }
            UpdateAction();
            ResizeContent();
        }

        void ResizeContent()
        {
            int available = Math.Max(250, panel.ClientSize.Width - panel.Padding.Horizontal - System.Windows.Forms.SystemInformation.VerticalScrollBarWidth - 8);
            foreach (F.Control control in panel.Controls)
            {
                control.Width = available;
                if (control is F.Label label) label.Height = Math.Max(24,
                    F.TextRenderer.MeasureText(label.Text, label.Font, new System.Drawing.Size(available, 0),
                        F.TextFormatFlags.WordBreak).Height + 8);
                if (control is F.CheckBox box) box.Height = Math.Max(52,
                    F.TextRenderer.MeasureText(box.Text, box.Font, new System.Drawing.Size(Math.Max(50, available - 28), 0),
                        F.TextFormatFlags.WordBreak).Height + 10);
            }
            status.Width = Math.Max(250, footer.ClientSize.Width - footer.Padding.Horizontal - 8);
        }
        panel.SizeChanged += (_, _) => ResizeContent();
        void UpdateAction()
        {
            install.Text = Workflow() == PcSetupWorkflow.LocalOrDirect && !choices.Values.Any(box => box.Checked)
                ? "Continue without extra components" : "Approve selected and continue";
        }
        workflowChoice.SelectedIndexChanged += (_, _) => { if (active == null) RefreshChoices(); };
        form.FormClosing += (_, e) => { if (active != null) { active.Cancel(); e.Cancel = true; } };
        cancel.Click += (_, _) => active?.Cancel();
        install.Click += async (_, _) =>
        {
            using var source = new CancellationTokenSource();
            active = source;
            install.Enabled = false;
            workflowChoice.Enabled = false;
            var workflow = Workflow();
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
                result = PcSetupWorkflowPolicy.Evaluate(workflow, items, selected.Select(i => i.Id)) switch
                {
                    PcSetupOutcome.Ready => 0,
                    PcSetupOutcome.RestartRequired => 3010,
                    PcSetupOutcome.Unsupported => throw new NotSupportedException("Automatic PC setup requires x64 Windows."),
                    _ => throw new InvalidOperationException("Components for the selected workflow need attention. Review eligible repairs, or select local/direct haptics to defer virtual DualSense requirements.")
                };
            }
            catch (Exception ex)
            {
                status.Text = ex is OperationCanceledException or System.ComponentModel.Win32Exception { NativeErrorCode: 1223 }
                    ? "Canceled. Select components to retry." : ex.Message + " Check network, disk space and open programs. Retry or close.";
                RefreshChoices();
                return;
            }
            finally { active = null; workflowChoice.Enabled = true; install.Enabled = true; cancel.Enabled = false; }
            form.Close();
        };
        RefreshChoices();
        F.Application.Run(form);
        return result;
    }
}
