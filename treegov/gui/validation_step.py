"""Step 4 of 5 in ModelWizard: Partition and Validation Scheme (Layer L2, DEC-55).

Architectural contract (docs/9.0 Section 2.4, DEC-47, DEC-55, REM-10):
- Pure Layer L2 QWizardPage: zero treegov.core, numpy, pandas, or scipy imports.
- Three mutually exclusive schemes with strict inactive-branch disabling (DEC-47):
  1. Stratified Holdout (``scheme="holdout"``): slider 50%-90% (default 70%)
     with visual train/test split bar.
  2. Stratified K-Fold Cross-Validation (``scheme="cv"``): ``QSpinBox`` ``k``
     in [2, 20] (default 5), validating minority class count >= k.
  3. No validation — 100% Training (``scheme="none"``): disables Holdout and
     CV controls and surfaces a persistent amber MRM warning banner
     (``QFrame#unvalidatedSchemeWarning``) noting ``n_test = 0`` and that
     external OOT validation remains available.
"""

from __future__ import annotations

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QRadioButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
    QWizardPage,
)

from treegov.gui.i18n import tr
from treegov.gui.theme import available_themes

__all__ = ["CV_K_DEFAULT", "CV_K_MAX", "CV_K_MIN", "ValidationStep"]

CV_K_MIN: int = 2
CV_K_MAX: int = 20
CV_K_DEFAULT: int = 5
HOLDOUT_MIN_PCT: int = 50
HOLDOUT_MAX_PCT: int = 90
HOLDOUT_DEFAULT_PCT: int = 70
DEFAULT_SEED: int = 42

_DEFAULT_THEME: str = available_themes()[0]


class ValidationStep(QWizardPage):
    """Step 4 of 5: Stratified Holdout or K-Fold Cross-Validation (mandatory)."""

    validation_changed = Signal()

    def __init__(
        self,
        *,
        theme: str = _DEFAULT_THEME,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme: str = theme
        self._n_rows: int = 0
        self._minority_count: int | None = None
        self._has_weight_col: bool = False

        self._build_ui()
        self.retranslate_ui()
        self._sync_scheme_controls()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)

        # Scheme selector: 3 mutually exclusive options (Holdout, K-Fold CV, None).
        self._group_scheme = QGroupBox()
        scheme_layout = QVBoxLayout(self._group_scheme)
        scheme_layout.setContentsMargins(12, 10, 12, 10)
        scheme_layout.setSpacing(6)

        self._scheme_group = QButtonGroup(self)
        self._scheme_group.setExclusive(True)

        self._rb_holdout = QRadioButton()
        self._rb_holdout.setObjectName("rbSchemeHoldout")
        self._rb_cv = QRadioButton()
        self._rb_cv.setObjectName("rbSchemeCV")
        self._rb_none = QRadioButton()
        self._rb_none.setObjectName("rbSchemeNone")

        self._scheme_group.addButton(self._rb_holdout)
        self._scheme_group.addButton(self._rb_cv)
        self._scheme_group.addButton(self._rb_none)
        self._rb_holdout.setChecked(True)

        scheme_layout.addWidget(self._rb_holdout)

        # Holdout controls: slider 50%-90% + visual train/test bar.
        self._holdout_box = QWidget()
        self._holdout_box.setObjectName("holdoutControlsBox")
        holdout_layout = QVBoxLayout(self._holdout_box)
        holdout_layout.setContentsMargins(24, 4, 0, 8)

        slider_row = QHBoxLayout()
        self._lbl_train = QLabel()
        self._slider_train = QSlider(Qt.Orientation.Horizontal)
        self._slider_train.setObjectName("sliderTrainFrac")
        self._slider_train.setRange(HOLDOUT_MIN_PCT, HOLDOUT_MAX_PCT)
        self._slider_train.setValue(HOLDOUT_DEFAULT_PCT)
        self._slider_train.setSingleStep(5)
        self._slider_train.setTickInterval(10)
        self._slider_train.setTickPosition(QSlider.TickPosition.TicksBelow)
        self._lbl_pct = QLabel()
        self._lbl_pct.setProperty("numeric", True)

        slider_row.addWidget(self._lbl_train)
        slider_row.addWidget(self._slider_train, 1)
        slider_row.addWidget(self._lbl_pct)
        holdout_layout.addLayout(slider_row)

        self._bar_split = QProgressBar()
        self._bar_split.setObjectName("barTrainTestSplit")
        self._bar_split.setRange(0, 100)
        self._bar_split.setValue(HOLDOUT_DEFAULT_PCT)
        self._bar_split.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._bar_split.setTextVisible(False)
        holdout_layout.addWidget(self._bar_split)

        self._lbl_holdout_summary = QLabel()
        self._lbl_holdout_summary.setObjectName("lblHoldoutSummary")
        self._lbl_holdout_summary.setProperty("role", "secondary")
        holdout_layout.addWidget(self._lbl_holdout_summary)
        scheme_layout.addWidget(self._holdout_box)

        scheme_layout.addWidget(self._rb_cv)

        # K-Fold CV controls: QSpinBox k in [2, 20].
        self._cv_box = QWidget()
        self._cv_box.setObjectName("cvControlsBox")
        cv_layout = QVBoxLayout(self._cv_box)
        cv_layout.setContentsMargins(24, 4, 0, 8)

        cv_row = QHBoxLayout()
        self._lbl_cv_k = QLabel()
        self._spin_cv_k = QSpinBox()
        self._spin_cv_k.setObjectName("spinCvK")
        self._spin_cv_k.setRange(CV_K_MIN, CV_K_MAX)
        self._spin_cv_k.setValue(CV_K_DEFAULT)
        cv_row.addWidget(self._lbl_cv_k)
        cv_row.addWidget(self._spin_cv_k)
        cv_row.addStretch(1)
        cv_layout.addLayout(cv_row)

        self._lbl_cv_summary = QLabel()
        self._lbl_cv_summary.setObjectName("lblCvSummary")
        self._lbl_cv_summary.setWordWrap(True)
        self._lbl_cv_summary.setTextFormat(Qt.TextFormat.RichText)
        cv_layout.addWidget(self._lbl_cv_summary)
        scheme_layout.addWidget(self._cv_box)

        scheme_layout.addWidget(self._rb_none)

        # Amber MRM warning banner for scheme="none" (DEC-55).
        self._none_warning_box = QFrame()
        self._none_warning_box.setObjectName("unvalidatedSchemeWarning")
        self._none_warning_box.setProperty("severity", "warn")
        self._none_warning_box.setVisible(False)
        nw_lay = QHBoxLayout(self._none_warning_box)
        nw_lay.setContentsMargins(10, 6, 10, 6)
        self._lbl_none_warning = QLabel()
        self._lbl_none_warning.setObjectName("lblUnvalidatedSchemeWarning")
        self._lbl_none_warning.setWordWrap(True)
        nw_lay.addWidget(self._lbl_none_warning, 1)
        scheme_layout.addWidget(self._none_warning_box)

        layout.addWidget(self._group_scheme)

        # Reproducible seed & optional weight-mass stratification (DEC-70).
        seed_form = QFormLayout()
        seed_form.setContentsMargins(4, 2, 4, 2)
        seed_form.setVerticalSpacing(8)
        self._lbl_seed = QLabel()
        self._spin_seed = QSpinBox()
        self._spin_seed.setObjectName("spinSeed")
        self._spin_seed.setRange(0, 2_147_483_647)
        self._spin_seed.setValue(DEFAULT_SEED)
        seed_form.addRow(self._lbl_seed, self._spin_seed)

        self._lbl_stratify_by = QLabel()
        self._lbl_stratify_by.setObjectName("lblStratifyBy")
        strat_host = QWidget()
        strat_row = QHBoxLayout(strat_host)
        strat_row.setContentsMargins(0, 0, 0, 0)
        strat_row.setSpacing(8)
        self._combo_stratify_by = QComboBox(strat_host)
        self._combo_stratify_by.setObjectName("comboStratifyBy")
        self._combo_stratify_by.addItem("", "count")
        self._combo_stratify_by.addItem("", "weight")
        self._lbl_stratify_hint = QLabel(strat_host)
        self._lbl_stratify_hint.setObjectName("lblStratifyHint")
        self._lbl_stratify_hint.setProperty("role", "secondary")
        self._lbl_stratify_hint.setWordWrap(True)
        strat_row.addWidget(self._combo_stratify_by, 0)
        strat_row.addWidget(self._lbl_stratify_hint, 1)
        seed_form.addRow(self._lbl_stratify_by, strat_host)
        layout.addLayout(seed_form)

        # Inline CV minority validation error.
        self._lbl_error = QLabel()
        self._lbl_error.setObjectName("lblValidationError")
        self._lbl_error.setProperty("severity", "crit")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setVisible(False)
        layout.addWidget(self._lbl_error)

        layout.addStretch(1)

        self._rb_holdout.toggled.connect(lambda _c: self._sync_scheme_controls())
        self._rb_cv.toggled.connect(lambda _c: self._sync_scheme_controls())
        self._rb_none.toggled.connect(lambda _c: self._sync_scheme_controls())
        self._slider_train.valueChanged.connect(self._on_slider_changed)
        self._spin_cv_k.valueChanged.connect(self._on_cv_k_changed)
        self._spin_seed.valueChanged.connect(lambda _v: self.validation_changed.emit())
        self._combo_stratify_by.currentIndexChanged.connect(
            lambda _i: self.validation_changed.emit()
        )

    # --- Context updates ---------------------------------------------------

    def set_dataset_context(
        self,
        *,
        n_rows: int,
        minority_class_count: int | None = None,
        has_weight_col: bool = False,
    ) -> None:
        """Update dataset row count, minority count, and weight availability."""
        self._n_rows = max(0, int(n_rows))
        self._minority_count = minority_class_count
        self._has_weight_col = bool(has_weight_col)
        self._sync_stratify_control()
        self._refresh_summaries()
        self._validate_cv_minority()
        self.completeChanged.emit()

    # --- Public getters ----------------------------------------------------

    def validation_scheme(self) -> str:
        """Return ``'holdout'``, ``'cv'``, or ``'none'`` (DEC-55)."""
        if self._rb_cv.isChecked():
            return "cv"
        if self._rb_none.isChecked():
            return "none"
        return "holdout"

    def set_validation_scheme(self, scheme: str) -> None:
        norm = str(scheme).strip().lower()
        if norm == "cv":
            self._rb_cv.setChecked(True)
        elif norm == "holdout":
            self._rb_holdout.setChecked(True)
        elif norm == "none":
            self._rb_none.setChecked(True)
        else:
            raise ValueError(
                f"Unsupported validation scheme: {scheme!r} "
                "(valid: 'holdout', 'cv', 'none')"
            )

    def train_frac(self) -> float:
        if self._rb_none.isChecked():
            return 1.0
        return round(float(self._slider_train.value()) / 100.0, 2)

    def cv_k(self) -> int:
        return int(self._spin_cv_k.value())

    def seed(self) -> int:
        return int(self._spin_seed.value())

    def stratify_by(self) -> str:
        """Return ``'weight'`` when weight stratification is enabled and selected, else ``'count'``."""
        if not self._combo_stratify_by.isEnabled():
            return "count"
        val = str(self._combo_stratify_by.currentData() or "count").strip().lower()
        return "weight" if val == "weight" else "count"

    def set_stratify_by(self, mode: str) -> None:
        norm = str(mode or "count").strip().lower()
        if norm not in ("count", "weight"):
            raise ValueError(
                f"Unsupported stratify_by mode: {mode!r} (valid: 'count', 'weight')"
            )
        idx = self._combo_stratify_by.findData(norm)
        if idx >= 0:
            self._combo_stratify_by.setCurrentIndex(idx)

    def _sync_stratify_control(self) -> None:
        is_none = self._rb_none.isChecked()
        can_weight = self._has_weight_col and not is_none
        self._combo_stratify_by.setEnabled(can_weight)
        self._lbl_stratify_by.setEnabled(can_weight)
        if not can_weight:
            idx = self._combo_stratify_by.findData("count")
            if idx >= 0 and self._combo_stratify_by.currentIndex() != idx:
                self._combo_stratify_by.setCurrentIndex(idx)
        if not self._has_weight_col:
            tip = tr("wiz2_s3_stratify_disabled_no_weight_tip")
        elif is_none:
            tip = tr("wiz2_s3_stratify_disabled_none_tip")
        else:
            tip = tr("wiz2_s3_stratify_active_tip")
        self._combo_stratify_by.setToolTip(tip)
        self._lbl_stratify_by.setToolTip(tip)
        self._lbl_stratify_hint.setText(tr("wiz2_s3_stratify_hint_no_weight"))
        self._lbl_stratify_hint.setVisible(not self._has_weight_col)

    # --- Internal logic ----------------------------------------------------

    def _sync_scheme_controls(self) -> None:
        is_holdout = self._rb_holdout.isChecked()
        is_cv = self._rb_cv.isChecked()
        is_none = self._rb_none.isChecked()

        self._holdout_box.setEnabled(is_holdout)
        for widget in (
            self._lbl_train,
            self._slider_train,
            self._lbl_pct,
            self._bar_split,
            self._lbl_holdout_summary,
        ):
            widget.setEnabled(is_holdout)

        self._cv_box.setEnabled(is_cv)
        for widget in (
            self._lbl_cv_k,
            self._spin_cv_k,
            self._lbl_cv_summary,
        ):
            widget.setEnabled(is_cv)

        self._none_warning_box.setVisible(is_none)
        self._sync_stratify_control()

        self._refresh_summaries()
        self._validate_cv_minority()
        self.validation_changed.emit()
        self.completeChanged.emit()

    def _on_slider_changed(self, value: int) -> None:
        self._bar_split.setValue(int(value))
        self._refresh_summaries()
        self.validation_changed.emit()

    def _on_cv_k_changed(self, _value: int) -> None:
        self._refresh_summaries()
        self._validate_cv_minority()
        self.validation_changed.emit()
        self.completeChanged.emit()

    def _refresh_summaries(self) -> None:
        train_pct = int(self._slider_train.value())
        test_pct = 100 - train_pct
        self._lbl_pct.setText(f"{train_pct}% / {test_pct}%")
        self._bar_split.setFormat(f"{train_pct}% / {test_pct}%")

        train_n = int(round(self._n_rows * train_pct / 100.0))
        test_n = max(0, self._n_rows - train_n)
        self._lbl_holdout_summary.setText(
            tr("wiz2_s3_holdout_fmt").format(
                train_pct=train_pct,
                train_n=train_n,
                test_pct=test_pct,
                test_n=test_n,
            )
        )

        # Escape dynamic text with html.escape(..., quote=True) (REM-10).
        notice_esc = html.escape(tr("step3_cv_notice"), quote=True)
        k_esc = html.escape(str(self.cv_k()), quote=True)
        self._lbl_cv_summary.setText(f"<b>k = {k_esc}</b> · {notice_esc}")

    def _validate_cv_minority(self) -> bool:
        if self.validation_scheme() != "cv":
            self._lbl_error.setVisible(False)
            self._lbl_error.setText("")
            return True
        if self._minority_count is not None and self._minority_count < self.cv_k():
            msg = tr("wiz2_s3_cv_err_minority").format(
                min_n=self._minority_count, k=self.cv_k()
            )
            self._lbl_error.setText(msg)
            self._lbl_error.setVisible(True)
            return False
        self._lbl_error.setVisible(False)
        self._lbl_error.setText("")
        return True

    def isComplete(self) -> bool:
        return self._validate_cv_minority()

    def validatePage(self) -> bool:
        return self._validate_cv_minority()

    def retheme(self, theme: str) -> None:
        """Store active theme (no hardcoded icons in Step 3)."""
        self._theme = theme

    def retranslate_ui(self) -> None:
        """Update all visible strings for the active language."""
        self.setTitle(tr("wiz2_s3_title"))
        self.setSubTitle(tr("wiz2_s3_subtitle"))
        self._group_scheme.setTitle(tr("step3_split_title"))
        self._rb_holdout.setText(tr("step3_scheme_partition"))
        self._rb_cv.setText(tr("step3_scheme_cv"))
        self._rb_none.setText(tr("step3_scheme_none"))
        self._lbl_none_warning.setText(tr("wiz2_s3_none_warning"))
        self._lbl_train.setText(tr("step3_train_label"))
        self._lbl_cv_k.setText(tr("step3_cv_k_label"))
        self._lbl_seed.setText(tr("step3_seed_label"))
        self._lbl_stratify_by.setText(tr("wiz2_s3_stratify_label"))
        self._combo_stratify_by.setItemText(0, tr("wiz2_s3_stratify_count"))
        self._combo_stratify_by.setItemText(1, tr("wiz2_s3_stratify_weight"))
        self._sync_stratify_control()
        self._refresh_summaries()
        self._validate_cv_minority()
