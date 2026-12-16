# Fixed model specifications

All models consume only the exposure coordinate for each eligible source/material/
property/exposure/condition/unit cohort. Spectroscopy properties are targets, never
extra inputs, so deployment needs no unmeasured property. No hyperparameter search
or model selection uses held-out measurements. Linear regression is the app default,
declared before evaluating results.

| Model | Specification |
|---|---|
| Linear | Training-only StandardScaler, ordinary least squares |
| Power law | SciPy least squares, y=y0+k*dose^n; exponent constrained to [0.1,5]; train-only numerical scaling; max 10,000 function evaluations |
| Random forest | 200 trees, minimum leaf size 2, seed 42, one worker |
| Gradient boosting | 100 estimators, learning rate .05, depth 2, minimum leaf size 2, seed 42 |
| Gaussian process | Training-only StandardScaler, normalized training targets, Constant*RBF+WhiteKernel, zero optimizer restarts, seed 42 |
| First-order kinetics (monotone) | SciPy least squares, y=y_inf+(y0-y_inf)*exp(-rate*dose); scaled rate in [0.01,50]; train-only scaling; saturates toward y_inf |
| Isotonic (monotone) | sklearn isotonic regression; rising or falling by the sign of the training Spearman correlation; flat outside the training range |
| Constant baseline (reference only) | Training mean for every dose; used in cross-validation to compute skill; not offered in the app |

See `src/models.py` for kernel bounds and complete definitions. Exponent/kernel bounds
are numerical assumptions fixed in advance, not demonstrated physical kinetics.
No property-specific parameter bounds or extrapolation guarantees are claimed.
Package defaults are recorded by the tested environment snapshot.

The two monotone models were added after the first five, as declared extensions with physical motivation: weathering responses usually move one way with exposure, and first-order kinetics is the standard form for consumption of a UV stabilizer. Their direction and parameters come only from each fit's training data. Adding them did not change any existing model or the linear app default.

Prediction intervals (nominal 90%) are calibrated and checked in `src/intervals.py`; see the intervals section of RESULTS.md.

Both interpolation and extrapolation hold out complete dose levels. The app will
reuse the interpolation-trained model without refitting on its test rows. Separate
benchmarks and failures are reported in `RESULTS.md` after Phase 5.
