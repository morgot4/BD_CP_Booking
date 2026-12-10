import httpx
import pytest

API: str = '/api/v1'
SEARCH: dict[str, str] = {'city': 'Казань', 'check_in': '2030-07-15', 'check_out': '2030-07-17', 'guest_count': '2'}
ROOM_PATH: str = f'{API}/hotels/1/rooms/2/decommission'


def test_decommission_removes_room_from_search_and_null_restores_it(api: httpx.Client) -> None:
    withdrawn = api.post(ROOM_PATH, json={'decommissioned_on': '2030-07-16'})
    unavailable = api.get(f'{API}/rooms/available', params=SEARCH)
    last_night = api.get(f'{API}/rooms/available', params={**SEARCH, 'check_out': '2030-07-16'})
    restored = api.post(ROOM_PATH, json={'decommissioned_on': None})
    available = api.get(f'{API}/rooms/available', params=SEARCH)

    assert withdrawn.status_code == restored.status_code == 200
    assert withdrawn.json()['decommissioned_on'] == '2030-07-16'
    assert unavailable.status_code == last_night.status_code == available.status_code == 200
    assert unavailable.json() == []
    assert [room['room_id'] for room in last_night.json()] == [2]
    assert restored.json()['decommissioned_on'] is None
    assert [room['room_id'] for room in available.json()] == [2]


def test_decommissioned_room_cannot_be_booked(api: httpx.Client) -> None:
    assert api.post(ROOM_PATH, json={'decommissioned_on': '2030-07-16'}).status_code == 200
    response = api.post(
        f'{API}/bookings',
        json={
            'guest_id': 1,
            'hotel_id': 1,
            'room_ids': [2],
            'guest_count': 2,
            'check_in': '2030-07-15',
            'check_out': '2030-07-17',
        },
    )

    assert response.status_code == 409
    assert response.json()['code'] == 'room_decommissioned'


@pytest.mark.parametrize(
    ('hotel_id', 'room_id', 'status', 'code'),
    [
        pytest.param(1, 3, 409, 'room_has_bookings', id='existing-reservation'),
        pytest.param(2, 2, 404, 'not_found', id='room-in-another-hotel'),
    ],
)
def test_decommission_requires_owned_room_without_active_bookings(
    *, api: httpx.Client, hotel_id: int, room_id: int, status: int, code: str
) -> None:
    response = api.post(
        f'{API}/hotels/{hotel_id}/rooms/{room_id}/decommission', json={'decommissioned_on': '2030-07-16'}
    )

    assert response.status_code == status
    assert response.json()['code'] == code


def test_occupancy_uses_the_room_inventory_for_each_night(api: httpx.Client) -> None:
    assert api.post(ROOM_PATH, json={'decommissioned_on': '2030-07-16'}).status_code == 200
    response = api.get(f'{API}/hotels/1/reports/occupancy', params={'date_from': '2030-07-14', 'date_to': '2030-07-18'})

    assert response.status_code == 200
    assert [day['total_rooms'] for day in response.json()] == [3, 3, 2, 2]


def test_invalid_phone_is_rejected(api: httpx.Client) -> None:
    response = api.post(f'{API}/guests', json={'full_name': 'Тест', 'email': 'new@example.org', 'phone': '123'})

    assert response.status_code == 422
    assert response.json()['detail'][0]['loc'] == ['body', 'phone']
