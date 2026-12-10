import asyncio

import asyncpg
import httpx
import pytest

from tests_functional.support import TestDatabase

API: str = '/api/v1'


@pytest.mark.parametrize(
    ('booking_id', 'total', 'paid', 'pending', 'refunded', 'due'),
    [
        pytest.param(1, '10500.00', '10500.00', '0.00', '0.00', '0.00', id='fully-paid'),
        pytest.param(2, '12200.00', '5000.00', '0.00', '0.00', '7200.00', id='partly-paid'),
        pytest.param(3, '0.00', '3500.00', '0.00', '3500.00', '0.00', id='cancelled-and-refunded'),
        pytest.param(4, '7600.00', '0.00', '7600.00', '0.00', '7600.00', id='pending-card-payment'),
    ],
)
def test_booking_balance_matches_ledger(
    *, api: httpx.Client, booking_id: int, total: str, paid: str, pending: str, refunded: str, due: str
) -> None:
    response = api.get(f'{API}/bookings/{booking_id}/balance')

    assert response.status_code == 200
    assert response.json() == {
        'total_amount': total,
        'paid_amount': paid,
        'pending_amount': pending,
        'refunded_amount': refunded,
        'balance_due': due,
    }


@pytest.mark.parametrize('route', [pytest.param('balance', id='balance'), pytest.param('payments', id='payments')])
def test_finance_reads_require_existing_booking(*, api: httpx.Client, route: str) -> None:
    response = api.get(f'{API}/bookings/999/{route}')

    assert response.status_code == 404
    assert response.json()['code'] == 'not_found'


def test_payment_list_nests_related_refunds(api: httpx.Client) -> None:
    response = api.get(f'{API}/bookings/3/payments')

    assert response.status_code == 200
    (payment,) = response.json()
    assert (payment['id'], payment['booking_id'], payment['amount']) == (3, 3, '3500.00')
    (refund,) = payment['refunds']
    assert (refund['id'], refund['payment_id'], refund['status']) == (1, 3, 'completed')


def test_cash_payment_reduces_balance_and_prevents_overpayment(api: httpx.Client) -> None:
    path = f'{API}/bookings/2/payments'
    request = {'amount': '5000.00', 'method': 'cash', 'staff_id': 1}

    accepted = api.post(path, json=request)
    excess = api.post(path, json={**request, 'amount': '2200.01'})

    assert accepted.status_code == 201
    assert (accepted.json()['status'], accepted.json()['accepted_by']) == ('succeeded', 1)
    assert api.get(f'{API}/bookings/2/balance').json()['balance_due'] == '2200.00'
    assert excess.status_code == 409
    assert excess.json()['code'] == 'overpayment'


def test_card_payment_reference_is_idempotent(api: httpx.Client) -> None:
    path = f'{API}/bookings/2/payments'
    request = {'amount': '2000.00', 'method': 'card', 'provider_ref': 'test-pay-2'}

    created = api.post(path, json=request)
    repeated = api.post(path, json=request)
    changed = api.post(path, json={**request, 'amount': '2000.01'})

    assert created.status_code == repeated.status_code == 201
    assert created.json() == repeated.json()
    assert created.json()['status'] == 'pending'
    assert [payment['id'] for payment in api.get(path).json()] == [2, created.json()['id']]
    assert changed.status_code == 409
    assert changed.json()['code'] == 'provider_ref_conflict'


@pytest.mark.parametrize(
    ('booking_id', 'payload', 'status', 'code'),
    [
        pytest.param(2, {'method': 'card'}, 422, 'provider_ref_required', id='card-reference-required'),
        pytest.param(2, {'method': 'cash'}, 422, 'staff_required', id='cash-staff-required'),
        pytest.param(
            2,
            {'method': 'cash', 'staff_id': 1, 'provider_ref': 'x'},
            422,
            'invalid_payment',
            id='cash-with-card-reference',
        ),
        pytest.param(3, {'method': 'cash', 'staff_id': 1}, 409, 'payment_not_allowed', id='cancelled-booking'),
        pytest.param(
            4, {'method': 'card', 'provider_ref': 'x'}, 409, 'overpayment', id='pending-card-reserves-balance'
        ),
    ],
)
def test_payment_rejects_invalid_input(
    *, api: httpx.Client, booking_id: int, payload: dict[str, object], status: int, code: str
) -> None:
    response = api.post(f'{API}/bookings/{booking_id}/payments', json={'amount': '100.00', **payload})

    assert response.status_code == status
    assert response.json()['code'] == code


def test_payment_result_accepts_repeated_result_and_rejects_changed_result(api: httpx.Client) -> None:
    path = f'{API}/payments/4/result'

    first = api.post(path, json={'status': 'succeeded'})
    repeat = api.post(path, json={'status': 'succeeded'})
    changed = api.post(path, json={'status': 'failed'})

    assert first.status_code == repeat.status_code == 200
    assert first.json() == repeat.json()
    assert first.json()['status'] == 'succeeded'
    assert api.get(f'{API}/bookings/4/balance').json()['balance_due'] == '0.00'
    assert changed.status_code == 409
    assert changed.json()['code'] == 'payment_already_processed'


def test_payment_rechecks_balance_under_booking_lock(*, api: httpx.Client, database: TestDatabase) -> None:
    response = asyncio.run(_post_payment_while_balance_changes(api=api, database=database))

    assert response.status_code == 409
    assert response.json()['code'] == 'overpayment'
    assert api.get(f'{API}/bookings/2/balance').json()['balance_due'] == '0.00'


async def _post_payment_while_balance_changes(*, api: httpx.Client, database: TestDatabase) -> httpx.Response:
    connection = await asyncpg.connect(database.dsn)
    try:
        async with connection.transaction():
            await connection.fetchval('SELECT id FROM bookings WHERE id = 2 FOR UPDATE')
            request = asyncio.create_task(
                asyncio.to_thread(
                    api.post,
                    f'{API}/bookings/2/payments',
                    json={'amount': '7200.00', 'method': 'cash', 'staff_id': 1},
                    timeout=6,
                )
            )
            await _wait_for_waiting_payment(connection)
            assert not request.done()
            await connection.execute("""
                INSERT INTO payments (booking_id, amount, method, status, accepted_by, completed_at)
                VALUES (2, 7200, 'cash', 'succeeded', 1, statement_timestamp())
            """)
        return await request
    finally:
        await connection.close()


async def _wait_for_waiting_payment(connection: asyncpg.Connection) -> None:
    query = """
        SELECT EXISTS (
            SELECT 1 FROM pg_stat_activity
            WHERE datname = current_database() AND pg_backend_pid() = ANY(pg_blocking_pids(pid))
        )
    """
    async with asyncio.timeout(4):
        while True:
            await connection.execute('SELECT pg_stat_clear_snapshot()')
            if await connection.fetchval(query):
                return
            await asyncio.sleep(0.05)
