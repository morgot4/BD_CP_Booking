import httpx


def test_rate_changes_at_start_of_new_version(api: httpx.Client) -> None:
    old_rate = api.get('/api/v1/rooms/2/rate', params={'on_date': '2030-07-14'})
    new_rate = api.get('/api/v1/rooms/2/rate', params={'on_date': '2030-07-15'})
    history = api.get('/api/v1/rooms/2/rates')

    assert old_rate.status_code == new_rate.status_code == history.status_code == 200
    assert old_rate.json() == {'valid_from': '2030-07-01', 'nightly_rate': '3500.00'}
    assert new_rate.json() == {'valid_from': '2030-07-15', 'nightly_rate': '4200.00'}
    assert [rate['valid_to'] for rate in history.json()] == ['2030-07-15', None]


def test_swagger_exposes_the_demo_booking_and_reports(api: httpx.Client) -> None:
    swagger = api.get('/docs')
    openapi = api.get('/openapi.json').json()

    assert swagger.status_code == 200
    assert 'Swagger UI' in swagger.text
    assert '/api/v1/hotels/{hotel_id}/reports/occupancy' in openapi['paths']
    booking_body = openapi['paths']['/api/v1/bookings']['post']['requestBody']['content']['application/json']
    assert booking_body['examples']['demo']['value']['room_ids'] == [2]
