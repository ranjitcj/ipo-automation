from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.db.base import Base
from app.database import get_db
from app.main import app

def test_case_create_and_read():
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    def db_override():
        with Session(engine) as db:
            yield db
            db.commit()
    app.dependency_overrides[get_db]=db_override
    try:
        with TestClient(app) as client:
            response=client.post("/api/v1/cases",json={"issuer_name":"Test","structure":"OFS","reference_date":"2026-10-15"})
            assert response.status_code==201
            cid=response.json()["id"]
            assert response.json()["reference_date"] == "2026-10-15"
            assert response.json()["created_at"]
            listed = client.get("/api/v1/cases").json()[0]
            assert listed["reference_date"] == "2026-10-15"
            assert listed["created_at"] == response.json()["created_at"]
            assert client.get("/api/v1/cases/"+cid).json()["issuer_name"]=="Test"
            assert client.get("/api/v1/cases/missing").status_code==404
            assert client.post("/api/v1/cases",json={"issuer_name":"Test","structure":"BAD"}).status_code==422
    finally:
        app.dependency_overrides.pop(get_db,None)
        engine.dispose()
