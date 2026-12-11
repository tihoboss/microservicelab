import os, uuid
import requests
from flask import Flask, request, Response, jsonify
from shared.http import problem

app=Flask(__name__)
SERVICES={
    "artist":os.getenv("ARTIST_SERVICE_URL","http://127.0.0.1:8001"),
    "resources":os.getenv("RESOURCE_SERVICE_URL","http://127.0.0.1:8002"),
    "schedule":os.getenv("SCHEDULE_SERVICE_URL","http://127.0.0.1:8003"),
    "assignments":os.getenv("ASSIGNMENT_SERVICE_URL","http://127.0.0.1:8004")
}

@app.get("/health")
def health():
    checks={}
    for name,url in SERVICES.items():
        try:
            r=requests.get(url+"/health",timeout=2); checks[name]="up" if r.ok else "down"
        except requests.RequestException: checks[name]="down"
    return jsonify({"service":"api-gateway","status":"healthy" if all(v=="up" for v in checks.values()) else "degraded","services":checks})

def forward(service,path):
    try:
        r=requests.request(request.method,f"{SERVICES[service]}/{path}",params=request.args,
            json=request.get_json(silent=True),headers={k:v for k,v in request.headers if k.lower() in ("content-type","idempotency-key")},
            data=request.get_data() if request.method in ("PUT","PATCH") and not request.is_json else None,timeout=15)
        return Response(r.content,status=r.status_code,content_type=r.headers.get("Content-Type","application/json"))
    except requests.RequestException:
        return problem("Service Unavailable",503,f"{service} service is unavailable")

for prefix,service in [("artist","artist"),("resources","resources"),("schedule","schedule"),("assignments","assignments")]:
    def make_view(svc):
        def view(path): return forward(svc,path)
        view.__name__=f"{svc}_proxy"
        return view
    app.add_url_rule(f"/{prefix}/<path:path>",endpoint=f"{prefix}_proxy",view_func=make_view(service),
        methods=["GET","POST","PUT","PATCH","DELETE"])

@app.post("/workflow/concerts")
def create_concert_workflow():
    key=request.headers.get("Idempotency-Key")
    if not key: return problem("Bad Request",400,"Idempotency-Key header is required")
    data=request.get_json(silent=True) or {}
    team_id=data.pop("team_id",None)
    if not team_id: return problem("Bad Request",400,"team_id is required")
    event_data={k:v for k,v in data.items() if k in {"title","artist_group_id","venue_id","start_time","end_time"}}
    event_key=f"{key}-event"
    assignment_key=f"{key}-assignment"
    try:
        event_r=requests.post(SERVICES["schedule"]+"/api/v1/events",json=event_data,
            headers={"Idempotency-Key":event_key},timeout=15)
        if not event_r.ok:
            return Response(event_r.content,status=event_r.status_code,content_type=event_r.headers.get("Content-Type","application/problem+json"))
        event=event_r.json()
        assignment_r=requests.post(SERVICES["assignments"]+"/api/v1/assignments",
            json={"event_id":event["id"],"team_id":team_id},
            headers={"Idempotency-Key":assignment_key},timeout=15)
        if not assignment_r.ok:
            if event_r.headers.get("Idempotency-Replayed") == "true":
                compensation_status="NOT_NEEDED_EXISTING_EVENT"
                detail="The event was returned from an earlier idempotent request; it was not cancelled."
            else:
                try:
                    compensation=requests.delete(SERVICES["schedule"]+f"/api/v1/events/{event['id']}",timeout=10)
                    compensation_status="COMPENSATED" if compensation.status_code==204 else "COMPENSATION_FAILED"
                except requests.RequestException:
                    compensation_status="COMPENSATION_FAILED"
                detail="Team assignment failed; compensation attempted to cancel the newly created event."
            failure=jsonify({"type":"about:blank","title":"Workflow failed","status":assignment_r.status_code,
                "detail":detail,"event_id":event["id"],"compensation":compensation_status,
                "cause":assignment_r.json()})
            failure.status_code=assignment_r.status_code
            failure.content_type="application/problem+json"
            return failure
        return jsonify({"status":"COMPLETED","event":event,"assignment":assignment_r.json()}),201
    except requests.RequestException:
        return problem("Service Unavailable",503,"A service required by the concert workflow is unavailable")

if __name__=="__main__":
    app.run(host="127.0.0.1",port=8000,debug=False)
