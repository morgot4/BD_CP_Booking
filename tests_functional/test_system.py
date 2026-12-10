import httpx

from tests_functional.support import TestDatabase


def test_root_redirects_to_swagger(api: httpx.Client) -> None:
    response = api.get('/')

    assert response.status_code == 307
    assert response.headers['location'] == '/docs'


def test_following_root_redirect_opens_swagger(api: httpx.Client) -> None:
    response = api.get('/', follow_redirects=True)

    assert response.status_code == 200
    assert response.url.path == '/docs'
    assert 'Swagger UI' in response.text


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
