"""Five fixed model specifications. Every learned quantity comes from fit inputs."""
from __future__ import annotations

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import spearmanr
from sklearn.isotonic import IsotonicRegression
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import ConstantKernel, RBF, WhiteKernel
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

GROUP_COLUMNS = [
    "source_id", "material", "property", "exposure_type",
    "exposure_conditions", "dose_unit", "unit",
]
MODEL_NAMES = (
    "linear", "power_law", "random_forest", "gradient_boosting", "gaussian_process",
    # Monotone extensions: each property moves in one direction with dose, set from training data.
    "first_order", "isotonic",
)
DEFAULT_MODEL = "linear"
# Reference only: predicts the training mean, ignoring dose. Used to judge whether a model's
# ±10% hits reflect learned dose dependence or merely a property that barely changes.
BASELINE_MODEL = "constant_baseline"


class PowerLawRegressor(RegressorMixin, BaseEstimator):
    """y0 + k * dose**n; fixed 0.1 <= n <= 5, with train-only numerical scaling.

    The fitted curve is evaluated as y0 + scaled_k * (dose/x_scale)**n.
    This is the same power law with k = scaled_k/x_scale**n. The upper
    and lower exponent bounds are numerical/identifiability assumptions,
    not constants selected using held-out results.
    """

    def __init__(self, max_nfev: int = 10000):
        self.max_nfev = max_nfev

    def fit(self, X, y):
        x = np.asarray(X, dtype=float).reshape(-1)
        y = np.asarray(y, dtype=float).reshape(-1)
        if len(x) != len(y) or not np.isfinite(x).all() or not np.isfinite(y).all():
            raise ValueError("power law requires equally sized finite X and y")
        if (x < 0).any() or len(np.unique(x)) < 3:
            raise ValueError("power law requires at least three distinct nonnegative doses")
        self.x_scale_ = max(float(x.max()), 1e-12)
        self.y_center_ = float(np.mean(y))
        self.y_scale_ = max(float(np.std(y)), 1e-12)
        xn = x / self.x_scale_
        yn = (y - self.y_center_) / self.y_scale_
        low = float(np.mean(yn[x == x.min()]))
        high = float(np.mean(yn[x == x.max()]))

        def residual(params):
            return params[0] + params[1] * xn ** params[2] - yn

        result = least_squares(
            residual, x0=[low, high - low, 1.0],
            bounds=([-np.inf, -np.inf, 0.1], [np.inf, np.inf, 5.0]),
            max_nfev=self.max_nfev,
        )
        if not result.success:
            raise RuntimeError(f"power law fit failed: {result.message}")
        self.y0_ = float(self.y_center_ + self.y_scale_ * result.x[0])
        self.scaled_k_ = float(self.y_scale_ * result.x[1])
        self.n_ = float(result.x[2])
        self.k_ = float(self.scaled_k_ / self.x_scale_ ** self.n_)
        self.n_features_in_ = 1
        return self

    def predict(self, X):
        if not hasattr(self, "n_"):
            raise ValueError("power law must be fitted before prediction")
        x = np.asarray(X, dtype=float).reshape(-1)
        if not np.isfinite(x).all() or (x < 0).any():
            raise ValueError("power law prediction requires finite nonnegative doses")
        return self.y0_ + self.scaled_k_ * (x / self.x_scale_) ** self.n_


def _check_training_doses(X, y):
    x = np.asarray(X, dtype=float).reshape(-1)
    y = np.asarray(y, dtype=float).reshape(-1)
    if len(x) != len(y) or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError("requires equally sized finite X and y")
    if (x < 0).any() or len(np.unique(x)) < 3:
        raise ValueError("requires at least three distinct nonnegative doses")
    return x, y


def _check_prediction_doses(estimator, X, fitted_attribute):
    if not hasattr(estimator, fitted_attribute):
        raise ValueError(f"{type(estimator).__name__} must be fitted before prediction")
    x = np.asarray(X, dtype=float).reshape(-1)
    if not np.isfinite(x).all() or (x < 0).any():
        raise ValueError("prediction requires finite nonnegative doses")
    return x


class FirstOrderRegressor(RegressorMixin, BaseEstimator):
    """First-order kinetics: y = y_inf + (y0 - y_inf) * exp(-rate * dose).

    Monotone in dose for any rate > 0, and saturating toward y_inf. Fitted by SciPy least
    squares on train-only scaled doses (dose / max training dose) and standardized values.
    The scaled rate is bounded to [0.01, 50], a numerical identifiability assumption fixed
    in advance. At the lower bound the curve is almost linear over the training range.
    """

    def __init__(self, max_nfev: int = 10000):
        self.max_nfev = max_nfev

    def fit(self, X, y):
        x, y = _check_training_doses(X, y)
        self.x_scale_ = max(float(x.max()), 1e-12)
        self.y_center_ = float(np.mean(y))
        self.y_scale_ = max(float(np.std(y)), 1e-12)
        xn, yn = x / self.x_scale_, (y - self.y_center_) / self.y_scale_
        start = float(np.mean(yn[x == x.min()]))
        end = float(np.mean(yn[x == x.max()]))

        def residual(params):
            plateau, amplitude, rate = params
            return plateau + amplitude * np.exp(-rate * xn) - yn

        result = least_squares(
            residual, x0=[end, start - end, 1.0],
            bounds=([-np.inf, -np.inf, 0.01], [np.inf, np.inf, 50.0]),
            max_nfev=self.max_nfev,
        )
        if not result.success:
            raise RuntimeError(f"first-order fit failed: {result.message}")
        plateau, amplitude, rate = result.x
        self.y_inf_ = float(self.y_center_ + self.y_scale_ * plateau)
        self.amplitude_ = float(self.y_scale_ * amplitude)
        self.y0_ = self.y_inf_ + self.amplitude_
        self.scaled_rate_ = float(rate)
        self.rate_ = float(rate / self.x_scale_)
        self.n_features_in_ = 1
        return self

    def predict(self, X):
        x = _check_prediction_doses(self, X, "rate_")
        return self.y_inf_ + self.amplitude_ * np.exp(-self.scaled_rate_ * x / self.x_scale_)


class MonotoneIsotonicRegressor(RegressorMixin, BaseEstimator):
    """Isotonic regression in dose; direction = sign of the training Spearman correlation.

    It makes no curve-shape assumption, only that the property moves one way with dose.
    Outside the training range it holds the boundary value (no trend extrapolation).
    Zero correlation is treated as increasing.
    """

    def fit(self, X, y):
        x, y = _check_training_doses(X, y)
        rho = spearmanr(x, y).statistic
        self.increasing_ = bool(not np.isfinite(rho) or rho >= 0)
        self.model_ = IsotonicRegression(increasing=self.increasing_, out_of_bounds="clip").fit(x, y)
        self.n_features_in_ = 1
        return self

    def predict(self, X):
        x = _check_prediction_doses(self, X, "model_")
        return self.model_.predict(x)


def make_model(name: str):
    if name == "first_order":
        return FirstOrderRegressor()
    if name == "isotonic":
        return MonotoneIsotonicRegressor()
    if name == BASELINE_MODEL:
        return DummyRegressor(strategy="mean")
    if name == "linear":
        return make_pipeline(StandardScaler(), LinearRegression())
    if name == "power_law":
        return PowerLawRegressor()
    if name == "random_forest":
        return RandomForestRegressor(n_estimators=200, min_samples_leaf=2, random_state=42, n_jobs=1)
    if name == "gradient_boosting":
        return GradientBoostingRegressor(
            n_estimators=100, learning_rate=0.05, max_depth=2,
            min_samples_leaf=2, random_state=42,
        )
    if name == "gaussian_process":
        kernel = (
            ConstantKernel(1.0, (1e-3, 1e3)) * RBF(1.0, (1e-2, 1e2))
            + WhiteKernel(0.1, (1e-6, 1e2))
        )
        return make_pipeline(StandardScaler(), GaussianProcessRegressor(
            kernel=kernel, normalize_y=True, alpha=1e-10,
            n_restarts_optimizer=0, random_state=42,
        ))
    raise ValueError(f"unknown model: {name}")


MODEL_SPECIFICATIONS = {
    "linear": "StandardScaler fitted on training doses; ordinary least squares; default app model declared in advance",
    "power_law": "SciPy least_squares; y0+k*dose^n; n in [0.1,5]; train-only x/y numerical scaling; max_nfev=10000",
    "random_forest": "200 trees; min_samples_leaf=2; random_state=42; n_jobs=1; otherwise sklearn defaults",
    "gradient_boosting": "100 estimators; learning_rate=.05; max_depth=2; min_samples_leaf=2; random_state=42",
    "gaussian_process": "train-only StandardScaler and normalize_y; Constant*RBF+WhiteKernel; 0 optimizer restarts; random_state=42",
    "first_order": "SciPy least_squares; y=y_inf+(y0-y_inf)*exp(-rate*dose); scaled rate in [0.01,50]; train-only x/y scaling; max_nfev=10000; monotone and saturating",
    "isotonic": "sklearn IsotonicRegression; direction from sign of training Spearman correlation (0 -> increasing); clipped (flat) outside training range",
    BASELINE_MODEL: "Reference only: sklearn DummyRegressor(strategy='mean'); predicts the training mean for every dose",
}
