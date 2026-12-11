"""Минимальные HTTP-моки внешних сервисов для контрактных проверок."""
from flask import Flask, jsonify, request
app=Flask(__name__)

@app.get("/health")
def health(): return jsonify(status="healthy",mock=True)

@app.get("/api/v1/groups/<int:group_id>")
def group(group_id):
    if group_id==404: return jsonify(error="not found"),404
    return jsonify(id=group_id,name="Mock Band",status="ACTIVE")

@app.get("/api/v1/venues/<int:venue_id>")
def venue(venue_id):
    if venue_id==404: return jsonify(error="not found"),404
    return jsonify(id=venue_id,name="Mock Venue",capacity=1000)

@app.get("/api/v1/events/<int:event_id>")
def event(event_id):
    if event_id==404: return jsonify(error="not found"),404
    return jsonify(id=event_id,title="Mock Concert",status="SCHEDULED")

@app.get("/api/v1/teams/<int:team_id>")
def team(team_id):
    if team_id==404: return jsonify(error="not found"),404
    return jsonify(id=team_id,name="Mock Crew",status="AVAILABLE")

if __name__=="__main__":
    app.run(host="127.0.0.1",port=8999,debug=False)
