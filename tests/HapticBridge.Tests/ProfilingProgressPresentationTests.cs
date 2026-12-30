using HapticBridge.Core.Spatial;
using HapticBridge.UI.Views;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public class ProfilingProgressPresentationTests
{
    [TestMethod]
    public void MissingAndInvalidTelemetryNeverFabricateTiming()
    {
        var m=new ProfilerProgressMetrics("Classifying observed sources",0,TimeSpan.Zero,0,null,null,null,null,null);
        StringAssert.Contains(MainWindow.LastResponseLabel(m),"No completed");
        Assert.IsNull(MainWindow.LastResponseTimingLabel(m));
        Assert.IsNull(MainWindow.SourceSelectionLabel(m));
        Assert.IsNull(MainWindow.ReviewProgressLabel(m));
        m=m with {RequestsCompleted=1,LastCompletionTokens=-1,LastCompletionTokensPerSecond=double.NaN,LastGenerationTime=TimeSpan.Zero};
        StringAssert.Contains(MainWindow.LastResponseLabel(m),"not reported");
        Assert.IsNull(MainWindow.LastResponseTimingLabel(m));
    }

    [TestMethod]
    public void RealReportedValuesAndBoundedSourceCountsHaveDistinctLabels()
    {
        var m=new ProfilerProgressMetrics("Validating candidate profile",2,TimeSpan.FromSeconds(9),0,100,128,16.5,null,256,
            17,4,3,14,false,TimeSpan.FromMilliseconds(150),TimeSpan.FromMilliseconds(7760));
        StringAssert.Contains(MainWindow.LastResponseLabel(m),"128 completion tokens");
        StringAssert.Contains(MainWindow.LastResponseLabel(m),"16.5 tok/s");
        Assert.AreEqual("Sources selected for review: 4 of 17 initially pending",MainWindow.SourceSelectionLabel(m));
        Assert.AreEqual("Reviewed this run: 3 · Still pending: 14",MainWindow.ReviewProgressLabel(m));
        StringAssert.Contains(MainWindow.LastResponseTimingLabel(m)!,"Prompt processing: 0.15 s");
        StringAssert.Contains(MainWindow.LastResponseTimingLabel(m)!,"Generation: 7.76 s");
        Assert.IsNull(MainWindow.SourceSelectionLabel(m with {SourcesInJob=18}));
        Assert.IsNull(MainWindow.ReviewProgressLabel(m with {CurrentlyPendingSourceIdentities=-1}));
    }
}
