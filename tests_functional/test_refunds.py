import httpx
import pytest

API: str = '/api/v1'


@pytest.mark.parametrize(
    ('path', 'room_id', 'reason'),
    [
        pytest.param('/bookings/2/cancel', None, 'booking_cancelled', id='whole-booking'),
        pytest.param('/bookings/2/rooms/3/cancel', 3, 'room_cancelled', id='last-room'),
    ],
)
def test_cancellation_reserves_refund_of_paid_amount(
    *, api: httpx.Client, path: str, room_id: int | None, reason: str
) -> None:
    cancelled = api.post(f'{API}{path}')
    response = api.get(f'{API}/hotels/1/refunds', params={'status': 'pending'})

    assert cancelled.status_code == response.status_code == 200
    (refund,) = response.json()
    assert (refund['booking_id'], refund['payment_id'], refund['amount']) == (2, 2, '5000.00')
    assert (refund['reason'], refund['room_id']) == (reason, room_id)
    assert api.get(f'{API}/bookings/2/balance').json()['balance_due'] == '0.00'


def test_cancellation_allocates_refund_to_most_recent_payments_first(api: httpx.Client) -> None:
    payment = api.post(
        f'{API}/bookings/2/payments',
        json={
            'amount': '2000.00',
            'method': 'card',
            'provider_ref': 'allocation-test',
        },
    )
    assert payment.status_code == 201
    payment_id = payment.json()['id']
    assert api.post(f'{API}/payments/{payment_id}/result', json={'status': 'succeeded'}).status_code == 200

    assert api.post(f'{API}/bookings/2/cancel').status_code == 200
    refunds = api.get(f'{API}/hotels/1/refunds', params={'status': 'pending'})

    assert refunds.status_code == 200
    assert [(refund['payment_id'], refund['amount']) for refund in refunds.json()] == [
        (payment_id, '2000.00'),
        (2, '5000.00'),
    ]


def test_late_card_success_after_rejection_creates_overpayment_refund(api: httpx.Client) -> None:
    _reject_booking_with_pending_card(api)
    waiting = api.get(f'{API}/hotels/2/refunds', params={'status': 'pending'})
    received = api.post(f'{API}/payments/4/result', json={'status': 'succeeded'})
    refunds = api.get(f'{API}/hotels/2/refunds', params={'status': 'pending'})

    assert waiting.status_code == received.status_code == refunds.status_code == 200
    assert waiting.json() == []
    (refund,) = refunds.json()
    assert (refund['payment_id'], refund['amount'], refund['reason']) == (4, '7600.00', 'overpayment')


@pytest.mark.parametrize(
    ('status', 'ids'),
    [pytest.param('completed', [1], id='completed-refunds'), pytest.param('pending', [], id='no-pending-refunds')],
)
def test_hotel_refunds_respects_status_filter(*, api: httpx.Client, status: str, ids: list[int]) -> None:
    response = api.get(f'{API}/hotels/1/refunds', params={'status': status})

    assert response.status_code == 200
    assert [refund['id'] for refund in response.json()] == ids


def test_administrator_can_complete_cash_refund_once(api: httpx.Client) -> None:
    assert api.post(f'{API}/bookings/2/cancel').status_code == 200
    path = f'{API}/refunds/2/complete'
    completed = api.post(path, json={'staff_id': 1})
    repeated = api.post(path, json={'staff_id': 1})

    assert completed.status_code == repeated.status_code == 200
    assert completed.json() == repeated.json()
    refund = completed.json()
    assert (refund['status'], refund['processed_by'], refund['provider_ref']) == ('completed', 1, None)
    assert refund['completed_at'] is not None


def test_housekeeper_cannot_complete_refund(api: httpx.Client) -> None:
    assert api.post(f'{API}/bookings/2/cancel').status_code == 200
    response = api.post(f'{API}/refunds/2/complete', json={'staff_id': 2})

    assert response.status_code == 409
    assert response.json()['code'] == 'staff_role_forbidden'
    assert api.get(f'{API}/hotels/1/refunds', params={'status': 'pending'}).json()[0]['id'] == 2


def test_card_refund_requires_and_records_provider_reference(api: httpx.Client) -> None:
    _reject_booking_with_pending_card(api)
    assert api.post(f'{API}/payments/4/result', json={'status': 'succeeded'}).status_code == 200
    path = f'{API}/refunds/2/complete'
    missing = api.post(path, json={'staff_id': 5})
    completed = api.post(path, json={'staff_id': 5, 'provider_ref': 'refund-4'})

    assert missing.status_code == 422
    assert missing.json()['code'] == 'provider_ref_required'
    assert completed.status_code == 200
    assert completed.json()['provider_ref'] == 'refund-4'
    assert completed.json()['status'] == 'completed'


def _reject_booking_with_pending_card(api: httpx.Client) -> None:
    response = api.patch(f'{API}/bookings/4/decision', json={'decision': 'cancelled', 'staff_id': 5})
    assert response.status_code == 200
    assert response.json()['status'] == 'cancelled'
