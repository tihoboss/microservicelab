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

app = Flask(__name__)
from shared.http import install_problem_details
install_problem_details(app)
Base.metadata.create_all(bind=engine)
with engine.begin() as conn:
    conn.execute(text("ALTER TABLE idempotency_records ADD COLUMN IF NOT EXISTS request_hash VARCHAR(64) NOT NULL DEFAULT ''"))
ARTIST_SERVICE_URL = os.getenv("ARTIST_SERVICE_URL", "http://127.0.0.1:8001")
RESOURCE_SERVICE_URL = os.getenv("RESOURCE_SERVICE_URL", "http://127.0.0.1:8002")

@app.get("/health")
def health():
    return jsonify({"status":"healthy","service":"schedule-service"})

def remote_exists(url, not_found_message, unavailable_message):
    try:
        r=requests.get(url,timeout=5)
        if r.status_code==404: return False, not_found_message
        r.raise_for_status()
        return True,None
    except requests.RequestException:
        return None,unavailable_message

def request_hash(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,default=str).encode()).hexdigest()

@app.post("/api/v1/events")
def create_event():
    db=SessionLocal()
    key=request.headers.get("Idempotency-Key")
    if not key:
        db.close()
        return problem("Bad Request",400,"Idempotency-Key header is required")
    try:
        data=schemas.EventCreate.model_validate(request.get_json(silent=True))
        body=data.model_dump(mode="json")
        digest=request_hash(body)
        old=db.query(models.IdempotencyRecord).filter_by(key=key).first()
        if old:
            if old.request_hash != digest:
                return problem("Conflict",409,"This Idempotency-Key was already used with a different request")
            replay = Response(old.response_body,status=old.response_status,content_type="application/json")
            replay.headers["Idempotency-Replayed"] = "true"
            return replay
        ok,msg=remote_exists(f"{ARTIST_SERVICE_URL}/api/v1/groups/{data.artist_group_id}","Artist group not found","Artist Service is unavailable")
        if ok is None: return problem("Service Unavailable",503,msg)
        if not ok: return problem("Not Found",404,msg)
        ok,msg=remote_exists(f"{RESOURCE_SERVICE_URL}/api/v1/venues/{data.venue_id}","Venue not found","Resource Service is unavailable")
        if ok is None: return problem("Service Unavailable",503,msg)
        if not ok: return problem("Not Found",404,msg)
        conflict=db.query(models.Event).filter(
            models.Event.start_time < data.end_time,
            models.Event.end_time > data.start_time,
            ((models.Event.artist_group_id==data.artist_group_id)|(models.Event.venue_id==data.venue_id)),
            models.Event.status != "CANCELLED"
        ).first()
        if conflict:
            return problem("Conflict",409,f"Schedule conflict with event {conflict.id}")
        event=models.Event(**data.model_dump())
        db.add(event); db.flush()
        result=schemas.EventResponse.model_validate(event).model_dump(mode="json")
        response_body=json.dumps(result)
        db.add(models.IdempotencyRecord(key=key,request_hash=digest,response_body=response_body,response_status=201))
        db.add(models.OutboxMessage(event_type="event.created",payload=json.dumps(result)))
        db.commit()
        return Response(response_body,status=201,content_type="application/json")
    except ValidationError as exc:
        db.rollback()
        return problem("Validation Error",400,str(exc))
    except IntegrityError:
        db.rollback()
        return problem("Conflict",409,"Idempotency-Key has already been processed")
    except Exception:
        db.rollback(); app.logger.exception("Could not create event")
        return problem("Internal Server Error",500,"The event could not be created")
    finally:
        db.close()

@app.get("/api/v1/events")
def get_events():
    db=SessionLocal()
    try:
        rows=db.query(models.Event).order_by(models.Event.id).all()
        return jsonify([schemas.EventResponse.model_validate(x).model_dump(mode="json") for x in rows])
    finally: db.close()

@app.get("/api/v1/events/<int:event_id>")
def get_event(event_id):
    db=SessionLocal()
    try:
        event=db.get(models.Event,event_id)
        if not event: return problem("Not Found",404,"Event not found")
        return jsonify(schemas.EventResponse.model_validate(event).model_dump(mode="json"))
    finally: db.close()

@app.delete("/api/v1/events/<int:event_id>")
def cancel_event(event_id):
    db=SessionLocal()
    try:
        event=db.get(models.Event,event_id)
        if not event: return problem("Not Found",404,"Event not found")
        event.status="CANCELLED"; db.commit()
        return "",204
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
                    db.rollback()
                    app.logger.exception("Outbox publish failed; will retry")
                    break
        finally:
            db.close()
        time.sleep(2)

def assignment_created(ch, method, properties, body):
    db=SessionLocal()
    try:
        data=json.loads(body)
        event=db.get(models.Event,int(data["event_id"]))
        if event and event.status != "CANCELLED":
            event.status="ASSIGNED"
            db.commit()
        ch.basic_ack(delivery_tag=method.delivery_tag)
    except Exception:
        db.rollback(); app.logger.exception("Could not process assignment.created")
        ch.basic_nack(delivery_tag=method.delivery_tag,requeue=True)
    finally: db.close()

def start_assignment_consumer():
    while True:
        try: consume("schedule_assignment_updates","assignment.created",assignment_created)
        except Exception:
            app.logger.exception("Assignment consumer disconnected; retrying")
            time.sleep(5)

def start_workers():
    threading.Thread(target=outbox_loop,daemon=True).start()
    threading.Thread(target=start_assignment_consumer,daemon=True).start()

if __name__=="__main__":
    start_workers()
    app.run(host="127.0.0.1",port=8003,debug=False,use_reloader=False)
