
import hashlib, json
from flask import Flask, request, jsonify, Response
from sqlalchemy.exc import IntegrityError
from pydantic import ValidationError

from app.database import Base, engine, SessionLocal
from app import models, schemas


app = Flask(__name__)
from shared.http import install_problem_details
install_problem_details(app)

Base.metadata.create_all(bind=engine)
from sqlalchemy import text
with engine.begin() as conn:
    conn.execute(text("ALTER TABLE idempotency_records ADD COLUMN IF NOT EXISTS request_hash VARCHAR(64) NOT NULL DEFAULT ''"))


@app.get("/health")
def health():
    return jsonify({
        "status": "healthy",
        "service": "artist-service"
    })


@app.post("/api/v1/groups")
def create_group():
    db = SessionLocal()
    key = request.headers.get("Idempotency-Key")
    if not key:
        db.close()
        return jsonify({"error": "Idempotency-Key header is required"}), 400
    try:
        data = schemas.GroupCreate.model_validate(request.get_json(silent=True))
        payload = data.model_dump()
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        old = db.query(models.IdempotencyRecord).filter_by(key=key).first()
        if old:
            if old.request_hash != fingerprint:
                return jsonify({"error": "Idempotency-Key reused with different request"}), 409
            return Response(old.response_body, status=old.response_status, content_type="application/json")
        group = models.ArtistGroup(**payload)
        db.add(group)
        db.flush()
        result = schemas.GroupResponse.model_validate(group).model_dump()
        body = json.dumps(result)
        db.add(models.IdempotencyRecord(key=key, request_hash=fingerprint, response_body=body, response_status=201))
        db.commit()
        return Response(body, status=201, content_type="application/json")
    except ValidationError as error:
        db.rollback()
        return jsonify({"error": "Validation Error", "details": error.errors(include_url=False)}), 400
    except IntegrityError:
        db.rollback()
        return jsonify({"error": "Group with this name already exists"}), 409
    finally:
        db.close()


@app.get("/api/v1/groups")
def get_groups():
    db = SessionLocal()

    try:
        groups = db.query(models.ArtistGroup).all()

        result = [
            schemas.GroupResponse.model_validate(group).model_dump()
            for group in groups
        ]

        return jsonify(result)

    finally:
        db.close()


@app.get("/api/v1/groups/<int:group_id>")
def get_group(group_id):
    db = SessionLocal()

    try:
        group = db.get(models.ArtistGroup, group_id)

        if not group:
            return jsonify({
                "error": "Group not found"
            }), 404

        return jsonify(
            schemas.GroupResponse.model_validate(group).model_dump()
        )

    finally:
        db.close()


@app.post("/api/v1/groups/<int:group_id>/members")
def add_member(group_id):
    db = SessionLocal()

    try:
        data = schemas.MemberCreate.model_validate(request.get_json())

        group = db.get(models.ArtistGroup, group_id)

        if not group:
            return jsonify({
                "error": "Group not found"
            }), 404

        member = models.Member(
            **data.model_dump(),
            group_id=group_id
        )

        db.add(member)
        db.commit()
        db.refresh(member)

        return jsonify(
            schemas.MemberResponse.model_validate(member).model_dump()
        ), 201

    except ValidationError as error:
        db.rollback()
        return jsonify({
            "error": "Validation Error",
            "details": error.errors(include_url=False)
        }), 400

    finally:
        db.close()


# Get all members of a group
@app.get("/api/v1/groups/<int:group_id>/members")
def get_members(group_id):
    db = SessionLocal()

    try:
        group = db.get(models.ArtistGroup, group_id)

        if not group:
            return jsonify({
                "error": "Group not found"
            }), 404

        members = (
            db.query(models.Member)
            .filter(models.Member.group_id == group_id)
            .all()
        )

        result = [
            schemas.MemberResponse.model_validate(member).model_dump()
            for member in members
        ]

        return jsonify(result)

    finally:
        db.close()


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=8001,
        debug=False, use_reloader=False
    )
