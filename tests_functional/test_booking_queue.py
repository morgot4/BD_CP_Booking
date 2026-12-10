import asyncio
import subprocess
from contextlib import AbstractContextManager

import httpx
import pytest

from tests_functional.support import TestDatabase, publish_job, wait_until

BOOKINGS_URL: str = '/api/v1/bookings'
BOOKING_REQUEST: dict[str, object] = {
    'guest_id': 1,
    'hotel_id': 1,
    'room_ids': [2],
    'guest_count': 2,
    'check_in': '2030-07-15',
    'check_out': '2030-07-17',
}
QUEUE_RESULTS_SQL: str = """
    SELECT status, attempts, booking_id, error_code
    FROM local_queue_booking_request
    ORDER BY status
"""

Worker = AbstractContextManager[subprocess.Popen[bytes]]


@pytest.mark.parametrize(
    ('room_ids', 'status', 'code'),
    [
        pytest.param([2, 2], 422, 'invalid_room_ids', id='duplicate-room-ids'),
        pytest.param([3], 409, 'rooms_unavailable', id='already-booked-room'),
    ],
)
def test_invalid_booking_request_is_never_enqueued(
    *,
    api: httpx.Client,
    database: TestDatabase,
    room_ids: list[int],
    status: int,
    code: str,
) -> None:
    response = api.post(BOOKINGS_URL, json={**BOOKING_REQUEST, 'room_ids': room_ids})

    assert response.status_code == status
    assert response.json()['code'] == code
    assert database.fetch(query=QUEUE_RESULTS_SQL) == []
    assert database.fetch(query='SELECT id FROM pgqueuer') == []


def test_enqueue_failure_rolls_back_the_request(*, api: httpx.Client, database: TestDatabase) -> None:
    database.execute("""
        CREATE FUNCTION reject_test_enqueue() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'intentional enqueue failure';
        END;
        $$;
        CREATE TRIGGER reject_test_enqueue BEFORE INSERT ON pgqueuer
        FOR EACH ROW EXECUTE FUNCTION reject_test_enqueue();
    """)

    response = api.post(BOOKINGS_URL, json=BOOKING_REQUEST)

    assert response.status_code == 500
    assert database.fetch(query=QUEUE_RESULTS_SQL) == []
    assert database.fetch(query='SELECT id FROM pgqueuer') == []


def test_competing_requests_create_one_booking(
    *,
    api: httpx.Client,
    database: TestDatabase,
    worker: Worker,
) -> None:
    _submit_booking(api)
    _submit_booking(api)
    assert api.get('/api/v1/guests/1/bookings').json() == []

    with worker:
        _wait_for_empty_queue(database)

    assert database.fetch(query=QUEUE_RESULTS_SQL) == [
        {'status': 'done', 'attempts': 1, 'booking_id': 5, 'error_code': None},
        {'status': 'rejected', 'attempts': 1, 'booking_id': None, 'error_code': 'rooms_unavailable'},
    ]
    assert [booking['id'] for booking in api.get('/api/v1/guests/1/bookings').json()] == [5]


def test_redelivery_uses_the_committed_result(*, api: httpx.Client, database: TestDatabase, worker: Worker) -> None:
    _submit_booking(api)
    job = database.fetch(query='SELECT entrypoint, payload FROM pgqueuer')[0]
    entrypoint, payload = job['entrypoint'], job['payload']
    assert isinstance(entrypoint, str) and isinstance(payload, bytes)

    with worker:
        _wait_for_empty_queue(database)
        asyncio.run(publish_job(database=database, entrypoint=entrypoint, payload=payload))
        _wait_for_empty_queue(database)

    assert database.fetch(query=QUEUE_RESULTS_SQL) == [
        {'status': 'done', 'attempts': 1, 'booking_id': 5, 'error_code': None},
    ]
    assert [booking['id'] for booking in api.get('/api/v1/guests/1/bookings').json()] == [5]


def test_worker_retries_a_failed_reservation(*, api: httpx.Client, database: TestDatabase, worker: Worker) -> None:
    database.execute("""
        CREATE SEQUENCE reservation_attempt;
        CREATE FUNCTION fail_first_reservation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF nextval('reservation_attempt') = 1 THEN
                RAISE EXCEPTION 'intentional reservation failure';
            END IF;
            RETURN NEW;
        END;
        $$;
        CREATE TRIGGER fail_first_reservation BEFORE INSERT ON bookings
        FOR EACH ROW EXECUTE FUNCTION fail_first_reservation();
    """)
    _submit_booking(api)

    with worker:
        _wait_for_empty_queue(database)

    (result,) = database.fetch(query=QUEUE_RESULTS_SQL)
    assert result['status'] == 'done'
    assert result['attempts'] == 2
    assert result['error_code'] is None
    assert [booking['id'] for booking in api.get('/api/v1/guests/1/bookings').json()] == [result['booking_id']]


def test_booking_checkout_starts_housekeeping_workflow(
    *,
    api: httpx.Client,
    database: TestDatabase,
    worker: Worker,
) -> None:
    _submit_booking(api)
    with worker:
        _wait_for_empty_queue(database)

    decision = api.patch(f'{BOOKINGS_URL}/5/decision', json={'decision': 'confirmed'})
    arrival = api.post(f'{BOOKINGS_URL}/5/rooms/2/check-in')
    departure = api.post(f'{BOOKINGS_URL}/5/rooms/2/check-out')

    assert decision.status_code == arrival.status_code == departure.status_code == 200
    assert decision.json()['total_amount'] == '8400.00'
    assert departure.json()['checked_out_at'] is not None
    history = api.get(f'{BOOKINGS_URL}/5/history').json()
    assert [entry['new_status'] for entry in history] == ['pending', 'confirmed', 'checked_in', 'checked_out']
    tasks = api.get('/api/v1/hotels/1/housekeeping-tasks', params={'status': 'pending'}).json()
    assert [(task['booking_id'], task['room_id']) for task in tasks] == [(5, 2)]
    task_url = f'/api/v1/housekeeping-tasks/{tasks[0]["id"]}'
    started = api.patch(task_url, json={'status': 'in_progress'})
    finished = api.patch(task_url, json={'status': 'done'})
    assert started.status_code == finished.status_code == 200
    assert finished.json()['status'] == 'done'


def _submit_booking(api: httpx.Client) -> None:
    response = api.post(BOOKINGS_URL, json=BOOKING_REQUEST)
    assert response.status_code == 200
    assert response.json() == {'status': 'ok'}


def _wait_for_empty_queue(database: TestDatabase) -> None:
    wait_until(
        ready=lambda: database.fetch(query='SELECT id FROM pgqueuer LIMIT 1') == [],
        description='PgQueuer to finish all jobs',
        timeout=20,
    )
