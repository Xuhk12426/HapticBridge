# Independent texture evaluation

The preselected extension contains seven materials absent from the original
development set, with three contact conditions per material. Source hashes and
selection evidence are in [independent_sources.json](independent_sources.json).
The unchanged nonlinear predictor and a linear reference were fit on the
original development split. Evaluation covers all 21 new material-condition
pairs at aligned timing and at ±100 ms offsets. Timestamp windows crossing
sensor gaps over 2 ms are omitted. There are 63 rows in the machine-readable
[receipt](INDEPENDENT_TEXTURE_EVALUATION.json).

At zero offset, the learned model has lower mean error than the linear
reference for 20 Hz–80 Hz and 80 Hz–200 Hz. For 200 Hz–400 Hz its mean RMSE is
0.866 versus 1.102 for the linear reference. Mean change RMSE is 0.701 versus
0.942 across all three bands. Individual material results vary. The lead
material has slightly worse 200 Hz–400 Hz RMSE than the linear reference,
1.048 versus 1.013. These normalized log-spectrum diagnostics support
additional independent trials, while leaving sensor coverage, contact
conditions, subject diversity, and physical use unqualified.

This receipt evaluates seven materials acquired after the prior four-material
development study. It is exploratory evidence from the same dataset and
protocol, not evidence of generalization to new sensors, users, devices, or
contact environments.
