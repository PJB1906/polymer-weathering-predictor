# Fixed model specifications

All five models consume only the exposure coordinate for each eligible source/material/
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

See `src/models.py` for kernel bounds and complete definitions. Exponent/kernel bounds
are numerical assumptions fixed in advance, not demonstrated physical kinetics.
No property-specific parameter bounds or extrapolation guarantees are claimed.
Package defaults are recorded by the tested environment snapshot.

Both interpolation and extrapolation hold out complete dose levels. The app will
reuse the interpolation-trained model without refitting on its test rows. Separate
benchmarks and failures are reported in `RESULTS.md` after Phase 5.
