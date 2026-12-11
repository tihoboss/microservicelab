from flask import Flask, jsonify
from shared.http import install_problem_details

def test_error_is_normalized_to_problem_details():
    app=Flask(__name__)
    install_problem_details(app)
    @app.get("/missing")
    def missing():
        return jsonify({"error":"Record not found"}),404
    response=app.test_client().get("/missing")
    assert response.status_code==404
    assert response.content_type.startswith("application/problem+json")
    data=response.get_json()
    assert data["title"]=="Request Failed"
    assert data["status"]==404
    assert "Record not found" in data["detail"]
