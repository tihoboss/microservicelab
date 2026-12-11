import os, json, hashlib, threading, time
import requests
from flask import Flask, request, jsonify, Response
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy import text
from app.database import Base, engine, SessionLocal
from app import models, schemas
from messaging.rabbitmq import publish_event, consume
from shared.http import problem

app=Flask(__name__)
Base.metadata.create_all(bind=engine)
with engine.begin() as conn:
    conn.execute(text("ALTER TABLE idempotency_records ADD COLUMN IF NOT EXISTS request_hash VARCHAR(64) NOT NULL DEFAULT ''"))
SCHEDULE_SERVICE_URL=os.getenv("SCHEDULE_SERVICE_URL","http://127.0.0.1:8003")
RESOURCE_SERVICE_URL=os.getenv("RESOURCE_SERVICE_URL","http://127.0.0.1:8002")

@app.get("/health")
def health(): return jsonify({"status":"healthy","service":"assignment-service"})

def exists(url,missing,unavailable):
    try:
        r=requests.get(url,timeout=5)
        if r.status_code==404: return False,missing
        r.raise_for_status(); return True,None
    except requests.RequestException: return None,unavailable

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,default=str).encode()).hexdigest()

@app.post("/api/v1/assignments")
def create_assignment():
    db=SessionLocal()
    key=request.headers.get("Idempotency-Key")
    if not key:
        db.close(); return problem("Bad Request",400,"Idempotency-Key header is required")
    try:
        data=schemas.AssignmentCreate.model_validate(request.get_json(silent=True))
        payload=data.model_dump(mode="json"); fingerprint=digest(payload)
        old=db.query(models.IdempotencyRecord).filter_by(key=key).first()
        if old:
            if old.request_hash != fingerprint:
                return problem("Conflict",409,"This Idempotency-Key was already used with a different request")
            return Response(old.response_body,status=old.response_status,content_type="application/json")
        try:
            event_response=requests.get(f"{SCHEDULE_SERVICE_URL}/api/v1/events/{data.event_id}",timeout=5)
            if event_response.status_code==404: return problem("Not Found",404,"Event not found")
            event_response.raise_for_status()
            if event_response.json().get("status")=="CANCELLED":
                return problem("Conflict",409,"Event is cancelled and cannot receive assignments")
        except requests.RequestException:
            return problem("Service Unavailable",503,"Schedule Service is unavailable")
        ok,msg=exists(f"{RESOURCE_SERVICE_URL}/api/v1/teams/{data.team_id}","Technical team not found","Resource Service is unavailable")
        if ok is None: return problem("Service Unavailable",503,msg)
        if not ok: return problem("Not Found",404,msg)
        old_assignment=db.query(models.TeamAssignment).filter_by(event_id=data.event_id,team_id=data.team_id).first()
        if old_assignment: return problem("Conflict",409,"This team is already assigned to this event")
        assignment=models.TeamAssignment(**payload)
        db.add(assignment); db.flush()
        result=schemas.AssignmentResponse.model_validate(assignment).model_dump()
        response_body=json.dumps(result)
        db.add(models.IdempotencyRecord(key=key,request_hash=fingerprint,response_body=response_body,response_status=201))
        db.add(models.OutboxMessage(event_type="assignment.created",payload=json.dumps(result)))
        db.commit()
        return Response(response_body,status=201,content_type="application/json")
    except ValidationError as exc:
        db.rollback(); return problem("Validation Error",400,str(exc))
    except IntegrityError:
        db.rollback(); return problem("Conflict",409,"Idempotency-Key has already been processed")
    except Exception:
        db.rollback(); app.logger.exception("Could not create assignment")
        return problem("Internal Server Error",500,"The assignment could not be created")
    finally: db.close()

@app.get("/api/v1/assignments")
def get_assignments():
    db=SessionLocal()
    try:
        rows=db.query(models.TeamAssignment).order_by(models.TeamAssignment.id).all()
        return jsonify([schemas.AssignmentResponse.model_validate(x).model_dump() for x in rows])
    finally: db.close()

@app.get("/api/v1/assignments/<int:assignment_id>")
def get_assignment(assignment_id):
    db=SessionLocal()
    try:
        row=db.get(models.TeamAssignment,assignment_id)
        if not row: return problem("Not Found",404,"Assignment not found")
        return jsonify(schemas.AssignmentResponse.model_validate(row).model_dump())
    finally: db.close()

@app.delete("/api/v1/assignments/<int:assignment_id>")
def delete_assignment(assignment_id):
    db=SessionLocal()
    try:
        row=db.get(models.TeamAssignment,assignment_id)
        if not row: return "",204
        db.delete(row); db.commit(); return "",204
    finally: db.close()

def event_created(ch,method,properties,body):
    db=SessionLocal()
    try:
        data=json.loads(body)
        message_id=str(data.get("id"))
        if not db.query(models.EventInbox).filter_by(message_id=message_id).first():
            db.add(models.EventInbox(message_id=message_id,event_type="event.created",payload=json.dumps(data)))
            db.commit()
        ch.basic_ack(delivery_tag=method.delivery_tag)
    except Exception:
        db.rollback(); app.logger.exception("Could not process event.created")
        ch.basic_nack(delivery_tag=method.delivery_tag,requeue=True)
    finally: db.close()

def outbox_loop():
    while True:
        db=SessionLocal()
        try:
            pending=db.query(models.OutboxMessage).filter_by(published=False).order_by(models.OutboxMessage.id).limit(20).all()
            for item in pending:
                try:
                    publish_event(item.event_type,json.loads(item.payload))
                    item.published=True
                    db.commit()
                except Exception:
                    db.rollback(); app.logger.exception("Assignment outbox publish failed; will retry")
                    break
        finally: db.close()
        time.sleep(2)

def start_event_consumer():
    while True:
        try: consume("assignment_new_events","event.created",event_created)
        except Exception:
            app.logger.exception("Event consumer disconnected; retrying")
            time.sleep(5)

if __name__=="__main__":
    threading.Thread(target=start_event_consumer,daemon=True).start()
    threading.Thread(target=outbox_loop,daemon=True).start()
    app.run(host="127.0.0.1",port=8004,debug=False,use_reloader=False)
