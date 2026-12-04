"""PostgreSQL integration test executed by the database CI job."""

import os

import pytest

from src.data_access import load_analytical_data
from src.database import (
    DatabaseSettings,
    connect_database,
    load_current_generation,
    synchronize_current_snapshot,
)

TEST_DATABASE_URL = os.environ.get("NGDP_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="NGDP_TEST_DATABASE_URL is available only in the PostgreSQL CI job.",
)


def test_current_snapshot_is_loaded_idempotently(snapshot_expected) -> None:
    settings = DatabaseSettings.from_url(TEST_DATABASE_URL or "")

    with connect_database(settings) as connection:
        first_result = synchronize_current_snapshot(connection)
        second_result = synchronize_current_snapshot(connection)

        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    COUNT(*),
                    MIN(period_start),
                    MAX(period_start),
                    SUM(production_mwh),
                    COUNT(DISTINCT energy_source)
                FROM ngdp.current_generation
                WHERE provider = %s AND table_id = %s
                """,
                ("Statistics Norway", "14091"),
            )
            row_count, period_start, period_end, total_mwh, source_count = (
                cursor.fetchone()
            )
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM ngdp.source_snapshot AS snapshot
                JOIN ngdp.dataset_source AS source
                    ON source.source_id = snapshot.source_id
                WHERE source.provider = %s AND source.table_id = %s
                """,
                ("Statistics Norway", "14091"),
            )
            snapshot_count = cursor.fetchone()[0]

    assert first_result.snapshot_id == second_result.snapshot_id
    assert first_result.observation_count == snapshot_expected.record_count
    assert second_result.observation_count == snapshot_expected.record_count
    assert second_result.snapshot_created is False
    assert snapshot_count == 1
    assert row_count == snapshot_expected.record_count
    assert source_count == len(snapshot_expected.sources)
    assert total_mwh == snapshot_expected.total_mwh
    assert period_start.isoformat() == snapshot_expected.period_start + "-01"
    assert period_end.isoformat() == snapshot_expected.period_end + "-01"


def test_postgresql_passes_the_analytical_adoption_gate(snapshot_expected) -> None:
    settings = DatabaseSettings.from_url(TEST_DATABASE_URL or "")

    with connect_database(settings) as connection:
        synchronize_current_snapshot(connection)
        database_data = load_current_generation(
            connection,
            provider="Statistics Norway",
            table_id="14091",
        )

    result = load_analytical_data(
        backend="postgresql",
        settings=settings,
    )

    assert len(database_data) == snapshot_expected.record_count
    assert result.backend == "postgresql"
    assert result.parity is not None
    assert result.parity.record_count == snapshot_expected.record_count
    assert result.parity.source_count == len(snapshot_expected.sources)
    assert result.parity.production_mwh_total == snapshot_expected.total_mwh
