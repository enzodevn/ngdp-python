"""Tests for canonical data loading and validation."""

from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from src.data_loading import (
    EnergyDataError,
    load_energy_data,
    validate_energy_data_frame,
)


def test_load_current_dataset(snapshot_expected) -> None:
    df = load_energy_data()

    assert len(df) == snapshot_expected.record_count
    assert df["date"].min() == pd.Timestamp(snapshot_expected.period_start)
    assert df["date"].max() == pd.Timestamp(snapshot_expected.period_end)
    assert set(df["energy_source"]) == {
        "Hydro power generation",
        "Wind power generation",
        "Solar power generation",
        "Thermal power generation",
    }
    assert not df.duplicated(subset=["energy_source", "date"]).any()
    actual = {
        (row.energy_source, row.date.strftime("%Y-%m")): Decimal(
            str(row.production_mwh)
        )
        for row in df.itertuples(index=False)
    }
    assert actual == snapshot_expected.records


def test_default_path_does_not_depend_on_current_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    snapshot_expected,
) -> None:
    monkeypatch.chdir(tmp_path)

    assert len(load_energy_data()) == snapshot_expected.record_count


def test_load_energy_data_rejects_missing_columns(tmp_path: Path) -> None:
    invalid_path = tmp_path / "invalid.csv"
    pd.DataFrame({"date": ["2025M01"]}).to_csv(invalid_path, index=False)

    with pytest.raises(EnergyDataError, match="Colunas obrigatórias ausentes"):
        load_energy_data(invalid_path)


def test_load_energy_data_rejects_duplicate_periods(tmp_path: Path) -> None:
    invalid_path = tmp_path / "duplicates.csv"
    pd.DataFrame(
        {
            "energy_source": ["1.1 Hydro", "1.1 Hydro"],
            "date": ["2025M01", "2025M01"],
            "production_mwh": [100, 110],
        }
    ).to_csv(invalid_path, index=False)

    with pytest.raises(EnergyDataError, match="duplicados"):
        load_energy_data(invalid_path)


def test_load_energy_data_rejects_duplicates_after_normalization(
    tmp_path: Path,
) -> None:
    invalid_path = tmp_path / "normalized-duplicates.csv"
    pd.DataFrame(
        {
            "energy_source": ["1.1 Hydro", "2.1 Hydro"],
            "date": ["2025M01", "2025M01"],
            "production_mwh": [100, 110],
        }
    ).to_csv(invalid_path, index=False)

    with pytest.raises(EnergyDataError, match="duplicados"):
        load_energy_data(invalid_path)


def test_load_energy_data_rejects_infinite_values(tmp_path: Path) -> None:
    invalid_path = tmp_path / "infinite.csv"
    pd.DataFrame(
        {
            "energy_source": ["1.1 Hydro"],
            "date": ["2025M01"],
            "production_mwh": [float("inf")],
        }
    ).to_csv(invalid_path, index=False)

    with pytest.raises(EnergyDataError, match="infinitos"):
        load_energy_data(invalid_path)


def test_validate_energy_data_frame_accepts_database_dates() -> None:
    data = pd.DataFrame(
        {
            "energy_source": ["Hydro power generation"],
            "date": [pd.Timestamp("2025-01-01").date()],
            "production_mwh": [100],
        }
    )

    validated = validate_energy_data_frame(data)

    assert validated.loc[0, "date"] == pd.Timestamp("2025-01-01")


def test_validate_energy_data_frame_rejects_non_month_start() -> None:
    data = pd.DataFrame(
        {
            "energy_source": ["Hydro power generation"],
            "date": ["2025-01-02"],
            "production_mwh": [100],
        }
    )

    with pytest.raises(EnergyDataError, match="primeiro dia"):
        validate_energy_data_frame(data)
