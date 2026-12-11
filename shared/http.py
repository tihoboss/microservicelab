from flask import jsonify
import json

def problem(title, status, detail, type_uri="about:blank"):
    response = jsonify({"type": type_uri, "title": title, "status": status, "detail": detail})
    response.status_code = status
    response.content_type = "application/problem+json"
    return response

def install_problem_details(app):
    @app.after_request
    def normalize_error_response(response):
        if response.status_code < 400 or response.content_type.startswith("application/problem+json"):
            return response
        if "application/json" not in response.content_type:
            return response
        try:
            payload = json.loads(response.get_data(as_text=True) or "{}")
        except (TypeError, ValueError):
            payload = {}
        detail = payload.get("message") or payload.get("error") or payload.get("detail") or "The request could not be completed"
        if payload.get("details"):
            detail = f"{detail}: {payload['details']}"
        replacement = problem("Request Failed", response.status_code, str(detail))
        replacement.headers["X-Request-ID"] = response.headers.get("X-Request-ID", "")
        return replacement
    return app
