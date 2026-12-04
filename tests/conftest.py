"""Independent expectations derived from the official raw snapshot."""

import csv
from dataclasses import dataclass
from decimal import Decimal

import pytest

from src.config import RAW_DATA_PATH


@dataclass(frozen=True)
class SnapshotExpectations:
    records: dict[tuple[str, str], Decimal]

    @property
    def record_count(self) -> int:
        return len(self.records)

    @property
    def sources(self) -> set[str]:
        return {source for source, _ in self.records}

    @property
    def months(self) -> set[str]:
        return {month for _, month in self.records}

    @property
    def period_start(self) -> str:
        return min(self.months)

    @property
    def period_end(self) -> str:
        return max(self.months)

    @property
    def total_mwh(self) -> Decimal:
        return sum(self.records.values(), Decimal("0"))

    @property
    def latest_month_mwh(self) -> Decimal:
        return sum(
            (
                value
                for (_, month), value in self.records.items()
                if month == self.period_end
            ),
            Decimal("0"),
        )


@pytest.fixture(scope="session")
def snapshot_expected() -> SnapshotExpectations:
    """Read raw cells without using NGDP's transformation or analytics code."""
    records: dict[tuple[str, str], Decimal] = {}
    with RAW_DATA_PATH.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, delimiter=";")
        next(reader)
        header = next(reader)
        assert header[0] == "production and consumption"
        assert all(column.startswith("Electricity power ") for column in header[1:])
        months = [
            column.removeprefix("Electricity power ").replace("M", "-")
            for column in header[1:]
        ]
        assert len(months) == len(set(months))

        for row in reader:
            assert len(row) == len(header)
            source = row[0].split(" ", 1)[1]
            for month, value in zip(months, row[1:], strict=True):
                if value == "..":
                    continue
                key = (source, month)
                assert key not in records
                amount = Decimal(value)
                assert amount.is_finite() and amount >= 0
                records[key] = amount

    assert records
    return SnapshotExpectations(records)
