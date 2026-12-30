"""Comprehensive tests for Amendment DEC-85: Group 1 Tabular Reader & OOT Hardening.

Covers:
- All 7 Group 1 formats (.csv comma/semicolon/latin-1, .csv.gz, .tsv, .txt pipe/tab,
  .xlsx, .parquet, .feather) for both ``read_tabular_file`` and ``iter_tabular_chunks``.
- Explicit rejection of unsupported formats (.xls, .py, .json, .pkl, .sav, .dta, .sas7bdat).
- End-to-end ``Session`` workflows across Group 1 formats: ``load_dataset``, ``load_oot``
  (extra-column tolerance, strict missing-column rejection, sequential OOT cohort
  reloadability, validate-then-commit atomicity), ``score_batch`` (``.csv`` and ``.parquet``
  output parity + formula protection), ``calculate_ecl``, and ``compare_champion_challenger``.
"""

from __future__ import annotations

import gzip
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from treegov.core._io_tabular import (
    SUPPORTED_BATCH_OUTPUT_SUFFIXES,
    SUPPORTED_TABULAR_SUFFIXES,
    detect_tabular_format,
    iter_tabular_chunks,
    read_tabular_file,
)
from treegov.core.session_state import FlowState, Session
from treegov.core.types import PredictorType, TargetType


def _make_credit_df(n_rows: int = 120, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    age = rng.integers(20, 65, size=n_rows)
    income = rng.integers(1500, 9000, size=n_rows).astype(float)
    seg = rng.choice(["A", "B", "C"], size=n_rows, p=[0.3, 0.3, 0.4])
    target = ((age >= 42) | (seg == "C")).astype(int)
    return pd.DataFrame(
        {
            "age": age,
            "income": income,
            "seg": seg,
            "target": target,
        }
    )


def _train_session_from_file(data_path: Path) -> Session:
    s = Session()
    s.load_dataset(str(data_path))
    s.fix_spec(
        target="target",
        spec={
            "age": PredictorType.CONTINUOUS,
            "income": PredictorType.CONTINUOUS,
            "seg": PredictorType.NOMINAL,
        },
        target_class=1,
        class_labels={0: "Good", 1: "Bad"},
    )
    s.partition(train_frac=0.7, seed=42)
    s.train(
        "CRT",
        target_type=TargetType.BINARY,
        max_depth=3,
        min_child_size=5,
    )
    return s


# ---------------------------------------------------------------------------
# 1. Unit tests for treegov.core._io_tabular (all 7 Group 1 formats + guards)
# ---------------------------------------------------------------------------


def test_detect_tabular_format_supported_and_rejected():
    assert SUPPORTED_TABULAR_SUFFIXES == (
        ".csv",
        ".csv.gz",
        ".tsv",
        ".txt",
        ".xlsx",
        ".parquet",
        ".feather",
    )
    assert SUPPORTED_BATCH_OUTPUT_SUFFIXES == (".csv", ".parquet")

    for suffix in SUPPORTED_TABULAR_SUFFIXES:
        assert detect_tabular_format(f"portfolio{suffix}") == suffix
        assert detect_tabular_format(f"PORTFOLIO{suffix.upper()}") == suffix

    for bad_ext in (".xls", ".py", ".json", ".pkl", ".sav", ".dta", ".sas7bdat", ".exe"):
        with pytest.raises(ValueError, match="unsupported tabular file format"):
            detect_tabular_format(f"legacy{bad_ext}")


def test_read_and_stream_all_group1_formats(tmp_path: Path):
    base_df = pd.DataFrame(
        {
            "id": [1, 2, 3, 4, 5, 6],
            "amount": [100.5, 250.0, 310.25, 420.0, 515.75, 630.0],
            "segment": ["A", "B", None, "A", "C", "B"],
            "target": [0, 1, 0, 1, 1, 0],
        }
    )

    # 1. Standard comma CSV
    p_csv = tmp_path / "comma.csv"
    base_df.to_csv(p_csv, index=False)

    # 2. Semicolon CSV
    p_semi = tmp_path / "semicolon.csv"
    base_df.to_csv(p_semi, sep=";", index=False)

    # 3. Latin-1 encoded CSV with accented characters
    p_latin = tmp_path / "latin1.csv"
    latin_df = pd.DataFrame(
        {"region": ["España", "Bogotá", "São Paulo", "México"], "target": [0, 1, 0, 1]}
    )
    latin_df.to_csv(p_latin, sep=";", index=False, encoding="latin-1")

    # 4. Gzipped CSV (.csv.gz)
    p_gz = tmp_path / "compressed.csv.gz"
    with gzip.open(p_gz, "wt", encoding="utf-8", newline="") as fh:
        base_df.to_csv(fh, index=False)

    # 5. TSV
    p_tsv = tmp_path / "tabbed.tsv"
    base_df.to_csv(p_tsv, sep="\t", index=False)

    # 6. Pipe-delimited and tab-delimited .txt
    p_txt_pipe = tmp_path / "pipe.txt"
    base_df.to_csv(p_txt_pipe, sep="|", index=False)
    p_txt_tab = tmp_path / "tab.txt"
    base_df.to_csv(p_txt_tab, sep="\t", index=False)

    # 7. Excel .xlsx
    p_xlsx = tmp_path / "sheet.xlsx"
    base_df.to_excel(p_xlsx, index=False, engine="openpyxl")

    # 8. Parquet .parquet
    p_pq = tmp_path / "data.parquet"
    base_df.to_parquet(p_pq, index=False, engine="pyarrow")

    # 9. Feather .feather
    p_fth = tmp_path / "data.feather"
    base_df.to_feather(p_fth)

    # Verify full reads and chunked streaming parity across all structured files
    for path in (p_csv, p_semi, p_gz, p_tsv, p_txt_pipe, p_txt_tab, p_xlsx, p_pq, p_fth):
        df = read_tabular_file(path, dtype={"segment": str})
        assert list(df.columns) == ["id", "amount", "segment", "target"]
        assert len(df) == 6
        assert pd.isna(df.loc[2, "segment"]), f"NaN turned into string for {path.name}"
        assert df.loc[0, "segment"] == "A"
        np.testing.assert_allclose(df["amount"].to_numpy(dtype=float), base_df["amount"].to_numpy())

        chunks = list(iter_tabular_chunks(path, chunksize=2, dtype={"segment": str}))
        assert len(chunks) == 3
        combined = pd.concat(chunks, ignore_index=True)
        assert len(combined) == 6
        assert pd.isna(combined.loc[2, "segment"])
        np.testing.assert_array_equal(combined["id"].to_numpy(), base_df["id"].to_numpy())

    # Verify Latin-1 fallback in both read_tabular_file and iter_tabular_chunks
    df_lat = read_tabular_file(p_latin)
    assert list(df_lat["region"]) == ["España", "Bogotá", "São Paulo", "México"]
    chunks_lat = list(iter_tabular_chunks(p_latin, chunksize=2))
    assert len(chunks_lat) == 2
    assert list(pd.concat(chunks_lat, ignore_index=True)["region"]) == [
        "España",
        "Bogotá",
        "São Paulo",
        "México",
    ]


def test_tabular_io_error_guards(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        read_tabular_file(tmp_path / "missing.csv")
    with pytest.raises(ValueError, match="chunksize"):
        list(iter_tabular_chunks(tmp_path / "missing.csv", chunksize=0))
    with pytest.raises(ValueError, match="chunksize"):
        list(iter_tabular_chunks(tmp_path / "missing.csv", chunksize=True))
    bad_xls = tmp_path / "legacy.xls"
    bad_xls.write_bytes(b"fake")
    with pytest.raises(ValueError, match="unsupported tabular file format"):
        read_tabular_file(bad_xls)


# ---------------------------------------------------------------------------
# 2. End-to-end Session ingestion across Group 1 formats
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("ext", [".xlsx", ".parquet", ".tsv", ".csv.gz", ".feather"])
def test_session_load_dataset_and_train_group1_formats(tmp_path: Path, ext: str):
    df = _make_credit_df(120, seed=7)
    data_path = tmp_path / f"credit{ext}"
    if ext == ".xlsx":
        df.to_excel(data_path, index=False, engine="openpyxl")
    elif ext == ".parquet":
        df.to_parquet(data_path, index=False, engine="pyarrow")
    elif ext == ".tsv":
        df.to_csv(data_path, sep="\t", index=False)
    elif ext == ".csv.gz":
        with gzip.open(data_path, "wt", encoding="utf-8", newline="") as fh:
            df.to_csv(fh, index=False)
    elif ext == ".feather":
        df.to_feather(data_path)

    s = _train_session_from_file(data_path)
    assert s.state.state is FlowState.TRAINED
    assert s.state.n_rows == 120
    assert s.state.n_cols == 4
    s.evaluate_oos(n_groups=5)
    assert s.state.oos_metrics is not None
    assert s.state.oos_metrics.gini is not None


# ---------------------------------------------------------------------------
# 3. OOT hardening: extra columns ignored, missing strictly rejected, reloadable
# ---------------------------------------------------------------------------


def test_load_oot_ignores_extra_columns_and_rejects_missing_atomically(tmp_path: Path):
    train_df = _make_credit_df(120, seed=11)
    train_csv = tmp_path / "train.csv"
    train_df.to_csv(train_csv, index=False)
    s = _train_session_from_file(train_csv)

    # OOT with extra 'id' and unused predictor 'notes' -> must succeed & log extra_cols_ignored=2
    oot_df = _make_credit_df(80, seed=22)
    oot_df.insert(0, "id", np.arange(1, len(oot_df) + 1))
    oot_df["unused_predictor"] = "extra_val"
    oot_xlsx = tmp_path / "oot_extra.xlsx"
    oot_df.to_excel(oot_xlsx, index=False, engine="openpyxl")

    st_loaded = s.load_oot(str(oot_xlsx))
    assert st_loaded.state is FlowState.OOT_LOADED
    assert st_loaded.n_oot == 80
    assert any("extra_cols_ignored=2" in ev for ev in st_loaded.event_log)
    assert list(s._df_oot.columns) == ["age", "income", "seg", "target"]

    st_eval = s.evaluate_oot(n_groups=5)
    assert st_eval.state is FlowState.OOT_EVALUATED
    assert st_eval.oot_report is not None
    first_report = st_eval.oot_report
    first_n_oot = st_eval.n_oot

    # Reload a second OOT cohort after OOT_EVALUATED -> clears stale report until evaluate_oot()
    oot_df_2 = _make_credit_df(95, seed=33)
    oot_df_2["client_id"] = np.arange(1000, 1000 + len(oot_df_2))
    oot_pq = tmp_path / "oot_second.parquet"
    oot_df_2.to_parquet(oot_pq, index=False, engine="pyarrow")

    st_reload = s.load_oot(str(oot_pq))
    assert st_reload.state is FlowState.OOT_LOADED
    assert st_reload.n_oot == 95
    assert st_reload.oot_report is None
    assert any("extra_cols_ignored=1" in ev for ev in st_reload.event_log)

    st_eval_2 = s.evaluate_oot(n_groups=5)
    assert st_eval_2.state is FlowState.OOT_EVALUATED
    assert st_eval_2.oot_report is not None
    assert st_eval_2.oot_report.n_oot == 95
    assert st_eval_2.oot_report is not first_report

    # Now attempt loading a broken 3rd OOT missing required column 'seg' -> atomic failure!
    bad_oot = _make_credit_df(50, seed=44).drop(columns=["seg"])
    bad_oot["id"] = np.arange(50)
    bad_csv = tmp_path / "oot_missing.csv"
    bad_oot.to_csv(bad_csv, index=False)

    cached_X_before = s._X_oot
    cached_report_before = s.state.oot_report
    with pytest.raises(ValueError, match="missing required columns"):
        s.load_oot(str(bad_csv))

    assert s.state.state is FlowState.OOT_EVALUATED
    assert s.state.n_oot == 95
    assert s.state.n_oot != first_n_oot
    assert s.state.oot_report is cached_report_before
    assert s._X_oot is cached_X_before


# ---------------------------------------------------------------------------
# 4. Batch scoring (.parquet/.xlsx input -> .parquet/.csv output), ECL & CC
# ---------------------------------------------------------------------------


def test_score_batch_group1_inputs_and_parquet_csv_output_parity(tmp_path: Path):
    train_df = _make_credit_df(120, seed=55)
    train_csv = tmp_path / "train.csv"
    train_df.to_csv(train_csv, index=False)
    s = _train_session_from_file(train_csv)

    # Create scoring cohort with an unseen category row AND a formula-like string column
    score_df = _make_credit_df(35, seed=66)
    score_df["account_note"] = "=SUM(A1:A2)"
    score_df.loc[5, "seg"] = "UNSEEN_Z"

    in_pq = tmp_path / "score_in.parquet"
    in_xlsx = tmp_path / "score_in.xlsx"
    score_df.to_parquet(in_pq, index=False, engine="pyarrow")
    # Write a clean note for .xlsx (Excel treats leading '=' as an unevaluated formula cell)
    score_df_xlsx = score_df.assign(account_note="NOTE_OK")
    score_df_xlsx.to_excel(in_xlsx, index=False, engine="openpyxl")

    out_pq = tmp_path / "scored.parquet"
    out_csv_from_xlsx = tmp_path / "scored_from_xlsx.csv"
    out_csv_from_pq = tmp_path / "scored_from_pq.csv"

    res_pq = s.score_batch(str(in_pq), str(out_pq), chunksize=10, unseen_policy="exclude")
    res_csv = s.score_batch(str(in_xlsx), str(out_csv_from_xlsx), chunksize=10, unseen_policy="exclude")
    res_csv_pq = s.score_batch(str(in_pq), str(out_csv_from_pq), chunksize=10, unseen_policy="exclude")

    assert res_pq["total_rows"] == 35
    assert res_csv["total_rows"] == 35
    assert res_csv_pq["total_rows"] == 35
    assert res_pq["scored_rows"] == res_csv["scored_rows"] == res_csv_pq["scored_rows"]
    assert res_pq["excluded_rows"] == res_csv["excluded_rows"] == res_csv_pq["excluded_rows"]

    df_pq = pd.read_parquet(out_pq)
    df_csv = pd.read_csv(out_csv_from_xlsx)
    df_csv_pq = pd.read_csv(out_csv_from_pq)

    assert len(df_pq) == 35
    assert len(df_csv) == 35
    assert list(df_pq.columns) == list(df_csv.columns)
    np.testing.assert_allclose(
        df_pq["treegov_pd"].to_numpy(dtype=float),
        df_csv["treegov_pd"].to_numpy(dtype=float),
        equal_nan=True,
    )
    assert list(df_pq["treegov_route_status"]) == list(df_csv["treegov_route_status"])
    # CSV anti-formula protection applied on string column from Parquet input
    assert df_csv_pq["account_note"].iloc[0] == "'=SUM(A1:A2)"

    # Unsupported output extension is rejected cleanly
    with pytest.raises(ValueError, match="unsupported output format"):
        s.score_batch(str(in_pq), str(tmp_path / "bad_out.xlsx"))


def test_ecl_and_champion_challenger_read_parquet_and_xlsx(tmp_path: Path):
    train_df = _make_credit_df(150, seed=77)
    train_csv = tmp_path / "train.csv"
    train_df.to_csv(train_csv, index=False)
    s = _train_session_from_file(train_csv)

    # Champion-Challenger on .parquet and .xlsx
    eval_pq = tmp_path / "eval.parquet"
    eval_xlsx = tmp_path / "eval.xlsx"
    train_df.to_parquet(eval_pq, index=False, engine="pyarrow")
    train_df.to_excel(eval_xlsx, index=False, engine="openpyxl")

    cc_pq = s.compare_champion_challenger(str(eval_pq), challenger_engine="CHAID")
    cc_xlsx = s.compare_champion_challenger(str(eval_xlsx), challenger_engine="CHAID")
    assert cc_pq["n_common_routed"] == cc_xlsx["n_common_routed"] == 150
    assert cc_pq["metrics"] == cc_xlsx["metrics"]

    # ECL on .parquet and .xlsx (BANKING mode)
    ecl_df = pd.DataFrame(
        {
            "exposure_id": ["E1", "E2", "E3", "E4"],
            "pd_initial": [0.02, 0.03, 0.05, 0.04],
            "pd_current": [0.02, 0.08, 0.20, 0.04],
            "pd_lifetime": [0.06, 0.20, 0.45, 0.10],
            "lgd": [0.45, 0.45, 0.50, 0.40],
            "ead": [10000.0, 20000.0, 15000.0, 12000.0],
            "days_past_due": [0, 35, 95, 0],
            "is_default": [False, False, True, False],
        }
    )
    ecl_pq = tmp_path / "portfolio.parquet"
    ecl_xlsx = tmp_path / "portfolio.xlsx"
    ecl_df.to_parquet(ecl_pq, index=False, engine="pyarrow")
    ecl_df.to_excel(ecl_xlsx, index=False, engine="openpyxl")

    res_ecl_pq = s.calculate_ecl(str(ecl_pq))
    res_ecl_xlsx = s.calculate_ecl(str(ecl_xlsx))
    assert res_ecl_pq["total_ecl_staged"] == pytest.approx(res_ecl_xlsx["total_ecl_staged"])
    assert res_ecl_pq["stage_counts"] == res_ecl_xlsx["stage_counts"]


# ---------------------------------------------------------------------------
# 5. DEC-85 addendum: numeric-coded population_col filter end-to-end
# ---------------------------------------------------------------------------


def test_population_ok_mask_numeric_and_string_edge_cases():
    from treegov.core._session_data import _population_ok_mask

    # int64 matched by integer or float-formatted string
    s_int = pd.Series([1, 2, 3, 1], dtype="int64")
    np.testing.assert_array_equal(_population_ok_mask(s_int, ("1",)), [True, False, False, True])
    np.testing.assert_array_equal(_population_ok_mask(s_int, ("1.0", "3")), [True, False, True, True])

    # float64 with NaN: NaN is always False even if "<NaN>" or "nan" is supplied
    s_flt = pd.Series([1.0, 2.0, np.nan, 1.5], dtype="float64")
    np.testing.assert_array_equal(
        _population_ok_mask(s_flt, ("1", "1.5", "<NaN>", "nan")),
        [True, False, False, True],
    )

    # Nullable Int64 with pd.NA
    s_nullable = pd.Series([1, pd.NA, 2], dtype="Int64")
    np.testing.assert_array_equal(_population_ok_mask(s_nullable, ("1.0",)), [True, False, False])

    # String column preserves exact string matching (no int/float coercion)
    s_str = pd.Series(["1", "1.0", "OK", None], dtype="object")
    np.testing.assert_array_equal(_population_ok_mask(s_str, ("1", "OK")), [True, False, True, False])


@pytest.mark.parametrize(
    ("train_dtype", "oot_dtype"),
    [
        ("int64", "int64"),
        ("float64", "float64"),
        ("float64", "int64"),
        ("int64", "float64"),
    ],
)
def test_numeric_population_filter_e2e_train_oos_and_oot(
    tmp_path: Path, train_dtype: str, oot_dtype: str
):
    """DEC-85 addendum: int64/float64 population_col works across fix_spec -> OOS -> OOT."""
    df_tr = _make_credit_df(160, seed=101)
    # 120 OK rows (code 1), 40 excluded rows (code 2)
    pop_tr = np.array([1] * 120 + [2] * 40, dtype=train_dtype)
    df_tr["pop_code"] = pop_tr
    tr_path = tmp_path / f"train_{train_dtype}_{oot_dtype}.parquet"
    df_tr.to_parquet(tr_path, index=False, engine="pyarrow")

    s = Session()
    s.load_dataset(str(tr_path))
    pop_profile = s.describe_population_column("pop_code")
    assert pop_profile["exists"] is True
    # Use the exact string token emitted by describe_population_column for the majority group (code 1)
    ok_token = pop_profile["values"][0][0]
    assert ok_token in ("1", "1.0")

    s.fix_spec(
        target="target",
        spec={
            "age": PredictorType.CONTINUOUS,
            "income": PredictorType.CONTINUOUS,
            "seg": PredictorType.NOMINAL,
        },
        target_class=1,
        class_labels={0: "Good", 1: "Bad"},
        population_col="pop_code",
        population_ok_values=(ok_token,),
    )
    assert len(s._population_ok_indices()) == 120

    s.partition(train_frac=0.7, seed=42)
    assert s.state.n_excluded_population == 40
    assert len(s.state.train_idx or ()) + len(s.state.test_idx or ()) == 120

    s.train("CRT", target_type=TargetType.BINARY, max_depth=3, min_child_size=5)
    s.evaluate_oos(n_groups=5)
    assert s.state.oos_metrics is not None
    assert s.state.oos_metrics.gini is not None

    # Load OOT with matching or cross int64/float64 population dtype
    df_oot = _make_credit_df(100, seed=202)
    df_oot["pop_code"] = np.array([1] * 75 + [2] * 25, dtype=oot_dtype)
    oot_path = tmp_path / f"oot_{train_dtype}_{oot_dtype}.parquet"
    df_oot.to_parquet(oot_path, index=False, engine="pyarrow")

    st_oot = s.load_oot(str(oot_path))
    assert st_oot.state is FlowState.OOT_LOADED
    assert st_oot.n_oot == 75
    assert st_oot.n_excluded_population_oot == 25

    st_eval = s.evaluate_oot(n_groups=5)
    assert st_eval.state is FlowState.OOT_EVALUATED
    assert st_eval.oot_report is not None
    assert st_eval.oot_report.n_oot == 75
