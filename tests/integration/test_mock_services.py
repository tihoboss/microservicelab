from mocks.mock_services import app

def test_mock_group_contract():
    response=app.test_client().get("/api/v1/groups/1")
    assert response.status_code==200
    assert response.get_json()["status"]=="ACTIVE"

def test_mock_not_found_contract():
    response=app.test_client().get("/api/v1/groups/404")
    assert response.status_code==404
