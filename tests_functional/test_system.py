import httpx

from tests_functional.support import TestDatabase


def test_health_reports_an_available_database(api: httpx.Client) -> None:
    response = api.get('/health')

    assert response.status_code == 200
    assert response.json() == {'status': 'ok'}


def test_health_recovers_after_a_closed_database_connection(*, api: httpx.Client, database: TestDatabase) -> None:
    terminated = database.fetch(
        query="""
        SELECT pg_terminate_backend(pid, 5000) AS terminated
        FROM pg_stat_activity
        WHERE datname = current_database() AND pid <> pg_backend_pid()
        """
    )
    assert terminated == [{'terminated': True}]

    response = api.get('/health')

    assert response.status_code == 200
    assert response.json() == {'status': 'ok'}
