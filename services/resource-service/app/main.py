
from flask import Flask, request, jsonify
from pydantic import ValidationError

from app.database import Base, engine, SessionLocal
from app import models, schemas

app = Flask(__name__)
from shared.http import install_problem_details
install_problem_details(app)

# Create database tables
Base.metadata.create_all(bind=engine)


@app.get("/health")
def health():
    return jsonify({
        "status": "healthy",
        "service": "resource-service"
    })


@app.post("/api/v1/venues")
def create_venue():
    db = SessionLocal()

    try:
        data = schemas.VenueCreate.model_validate(request.get_json())

        venue = models.Venue(**data.model_dump())

        db.add(venue)
        db.commit()
        db.refresh(venue)

        result = schemas.VenueResponse.model_validate(venue)

        return jsonify(result.model_dump()), 201

    except ValidationError as error:
        db.rollback()

        return jsonify({
            "error": "Validation Error",
            "details": error.errors(include_url=False)
        }), 400

    finally:
        db.close()


@app.get("/api/v1/venues")
def get_venues():
    db = SessionLocal()

    try:
        venues = db.query(models.Venue).all()

        result = [
            schemas.VenueResponse.model_validate(venue).model_dump()
            for venue in venues
        ]

        return jsonify(result)

    finally:
        db.close()


@app.get("/api/v1/venues/<int:venue_id>")
def get_venue(venue_id):
    db = SessionLocal()

    try:
        venue = db.get(models.Venue, venue_id)

        if not venue:
            return jsonify({"error": "Venue not found"}), 404

        result = schemas.VenueResponse.model_validate(venue)

        return jsonify(result.model_dump())

    finally:
        db.close()



@app.post("/api/v1/teams")
def create_team():
    db = SessionLocal()

    try:
        data = schemas.TeamCreate.model_validate(request.get_json())

        team = models.TechnicalTeam(**data.model_dump())

        db.add(team)
        db.commit()
        db.refresh(team)

        result = schemas.TeamResponse.model_validate(team)

        return jsonify(result.model_dump()), 201

    except ValidationError as error:
        db.rollback()

        return jsonify({
            "error": "Validation Error",
            "details": error.errors(include_url=False)
        }), 400

    finally:
        db.close()


@app.get("/api/v1/teams")
def get_teams():
    db = SessionLocal()

    try:
        teams = db.query(models.TechnicalTeam).all()

        result = [
            schemas.TeamResponse.model_validate(team).model_dump()
            for team in teams
        ]

        return jsonify(result)

    finally:
        db.close()


@app.get("/api/v1/teams/<int:team_id>")
def get_team(team_id):
    db = SessionLocal()

    try:
        team = db.get(models.TechnicalTeam, team_id)

        if not team:
            return jsonify({"error": "Technical team not found"}), 404

        result = schemas.TeamResponse.model_validate(team)

        return jsonify(result.model_dump())

    finally:
        db.close()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8002, debug=False, use_reloader=False)
