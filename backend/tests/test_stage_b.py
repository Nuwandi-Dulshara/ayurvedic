from datetime import date, timedelta
from uuid import uuid4
import json

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from starlette.websockets import WebSocketDisconnect

from app.database import SessionLocal, engine
from app.main import app
from app.routers.auth import create_user

API = "/api/v1"
PASSWORD = "test-password-123"
ORIGIN = "http://localhost:5173"


def profile():
    return {"fullName":"Test account","dateOfBirth":"1990-01-01","gender":"Prefer not to say",
            "email":uuid4().hex + "@example.com","mobile":"0771234567","address":"Test address",
            "password":PASSWORD,"consent":True}


def csrf(client):
    return {"X-XSRF-TOKEN":client.cookies["XSRF-TOKEN"]}


def checked(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def login(client, username):
    return checked(client.post(API + "/auth/login",json={"username":username,"password":PASSWORD}))["user"]


def patient(client):
    username = checked(client.post(API + "/auth/register/patient",json=profile()),201)["username"]
    login(client,username)
    return username


def administrator(client):
    with SessionLocal() as db:
        user = create_user(db,"admin","Test Admin",uuid4().hex+"@example.com",PASSWORD)
        db.commit()
        username = user.username
    login(client,username)
    return username


def practitioner(client):
    identity = uuid4().hex
    details = {**profile(),"identityNumber":identity,"registrationNumber":identity,
               "registeringAuthority":"Isolated test authority","specializations":"Test specialization",
               "yearsOfExperience":"12","clinicName":"Test clinic","district":"Test district","city":"Test city",
               "clinicAddress":"Test address","consultationType":"Both","consultationFee":"100",
               "availableDays":"Monday, Tuesday","languages":"English","declaration":"true",
               "qualifications":json.dumps([{"degree":"Test qualification","institution":"Test institution","year":2012}]),
               "consent":"true"}
    files = [("profilePhoto",("photo.jpg",b"\xff\xd8\xfffixture","image/jpeg"))]
    files += [(kind,("fixture.pdf",b"%PDF-1.4\nfixture","application/pdf")) for kind in
              ("registrationCertificate","qualificationCertificates","identityDocument")]
    created = checked(client.post(API + "/auth/register/doctor", data=details, files=files),201)
    assert created["verificationStatus"] == "pending"
    login(client,created["username"])
    return created["username"]


def approve(doctor, admin):
    verification = checked(doctor.get(API + "/doctor/verification"))
    identifier = verification["id"]
    url = f"{API}/admin/verifications/{identifier}"
    checked(admin.post(url+"/review",json={"reason":"Test review"},headers=csrf(admin)))
    checked(admin.post(url+"/approve",json={"reason":"No evidence"},headers=csrf(admin)),422)
    checked(admin.post(url+"/approve",json={"reason":"Test approval","evidence":"Isolated fixture evidence"},headers=csrf(admin)))
    return verification


def consented_prediction(client, symptoms="headache; fever"):
    return {"modelInput":{"Symptoms":symptoms},"safetyScreening":{"pregnancyStatus":"Unsure"},"context":{"age":37},"consent":True}


def test_migrations_and_readiness():
    command.check(Config("alembic.ini"))
    assert len(inspect(engine).get_table_names()) == 38
    with engine.connect() as connection:
        assert connection.scalar(text("PRAGMA foreign_keys")) == 1
    with TestClient(app) as client:
        assert checked(client.get(API+"/health")) == {"status":"ok"}
        assert checked(client.get(API+"/readiness"))["prediction"] == "unavailable"


def test_auth_roles_sessions_origin_and_csrf():
    with TestClient(app) as client:
        assert client.get(API+"/patient/dashboard").status_code == 401
        assert checked(client.get(API+"/auth/session")) == {"user": None}
        name = patient(client)
        assert name.startswith("P-")
        assert checked(client.get(API+"/auth/me"))["user"]["role"] == "patient"
        assert client.get(API+"/admin/dashboard").status_code == 403
        assert client.post(API+"/auth/logout").status_code == 403
        assert client.post(API+"/auth/logout",headers={**csrf(client),"Origin":"https://invalid.example"}).status_code == 403
        assert client.post(API+"/auth/logout",headers=csrf(client)).status_code == 200
        assert client.get(API+"/auth/me").status_code == 401
        assert client.post(API+"/auth/login",json={"username":name,"password":"wrong"}).status_code == 401


def test_doctor_registration_verification_and_suspension():
    with TestClient(app) as doctor, TestClient(app) as admin, TestClient(app) as visitor:
        administrator(admin)
        ref = practitioner(doctor)
        assert doctor.get(API+"/doctor/dashboard").status_code == 403
        assert visitor.get(API+"/doctors/"+ref).status_code == 404
        verification = approve(doctor,admin)
        assert doctor.get(API+"/doctor/dashboard").status_code == 200
        assert checked(visitor.get(API+"/doctors/"+ref))["verified"] is True
        document = verification["documents"][0]["id"]
        assert visitor.get(f"{API}/verification/documents/{document}").status_code == 401
        assert doctor.get(f"{API}/verification/documents/{document}").status_code == 200
        checked(admin.post(f"{API}/admin/doctors/{ref}/suspend",json={"reason":"Test suspension"},headers=csrf(admin)))
        assert visitor.get(API+"/doctors/"+ref).status_code == 404
        assert doctor.get(API+"/auth/me").status_code == 401


def test_prediction_availability_consent_and_ownership():
    with TestClient(app) as owner, TestClient(app) as outsider:
        patient(owner)
        patient(outsider)
        invalid = {**consented_prediction(owner),"consent":False}
        assert owner.post(API+"/predictions",json=invalid,headers=csrf(owner)).status_code == 422
        invalid = {**consented_prediction(owner),"modelInput":{"Symptoms":"Headache","age":25}}
        assert owner.post(API+"/predictions",json=invalid,headers=csrf(owner)).status_code == 422
        data = checked(owner.post(API+"/predictions",json=consented_prediction(owner),headers=csrf(owner)),201)
        assert data["status"] == "model_unavailable"
        assert "possibleConditions" not in data
        assert checked(owner.get(API+"/predictions"))["items"][0]["id"] == data["id"]
        assert outsider.get(API+"/predictions/"+data["id"]).status_code == 404


def test_care_workflow_messages_appointments_medical_records():
    with TestClient(app) as owner, TestClient(app) as doctor, TestClient(app) as admin, TestClient(app) as outsider:
        patient(owner)
        patient(outsider)
        administrator(admin)
        doctor_id = practitioner(doctor)
        data = {"doctorId":doctor_id,"reason":"Test consult","consultationType":"Online"}
        assert owner.post(API+"/consultations",json=data,headers=csrf(owner)).status_code == 404
        approve(doctor,admin)
        assert any(item["id"] == doctor_id for item in checked(owner.get(API+"/patient/doctor-recommendations"))["items"])
        assert owner.post(API+"/consultations",json={**data,"symptomSummary":"Test", "healthRecordConsent":False},headers=csrf(owner)).status_code == 422
        consultation = checked(owner.post(API+"/consultations",json=data,headers=csrf(owner)),201)
        consultation_id = consultation["id"]
        assert checked(owner.get(API+"/conversations"))["items"] == []
        assert outsider.get(API+"/consultations/"+consultation_id).status_code == 404
        checked(doctor.post(API+"/consultations/"+consultation_id+"/accept",json={},headers=csrf(doctor)))
        conversation_id = checked(owner.get(API+"/conversations"))["items"][0]["id"]
        path = f"{API}/conversations/{conversation_id}"
        assert outsider.get(path).status_code == 404
        with pytest.raises(WebSocketDisconnect):
            with outsider.websocket_connect(path+"/ws",headers={"Origin":ORIGIN}):
                pass
        with doctor.websocket_connect(path+"/ws",headers={"Origin":ORIGIN}) as stream, doctor.websocket_connect(
                API+"/notifications/ws",headers={"Origin":ORIGIN}) as updates:
            message = checked(owner.post(path+"/messages",json={"text":"Test conversation"},headers=csrf(owner)),201)
            assert stream.receive_json()["type"] == "conversation_updated"
            assert updates.receive_json()["type"] == "notifications_updated"
        assert message["text"] == "Test conversation"
        assert checked(doctor.get(path))["unreadCount"] == 1
        checked(doctor.post(path+"/read",headers=csrf(doctor)))
        assert checked(owner.get(path))["messages"][0]["readAt"]
        assert admin.get(path).status_code == 403
        assert "reason" not in checked(admin.get(API+"/admin/consultations/"+consultation_id))
        day = (date.today()+timedelta(days=2)).isoformat()
        slot = {"date":day,"startTime":"10:00","endTime":"12:00","appointmentDuration":30,"consultationType":"Online"}
        checked(doctor.post(API+"/doctor/availability",json=slot,headers=csrf(doctor)),201)
        booking = {"consultationId":consultation_id,"date":day,"time":"10:00","consultationType":"Online"}
        appointment = checked(owner.post(API+"/appointments",json=booking,headers=csrf(owner)),201)
        assert owner.post(API+"/appointments",json=booking,headers=csrf(owner)).status_code == 409
        appointment_path = API+"/appointments/"+appointment["id"]
        checked(doctor.post(appointment_path+"/confirm",json={"meetingUrl":""},headers=csrf(doctor)))
        checked(owner.post(appointment_path+"/reschedule",json={"date":day,"time":"11:00"},headers=csrf(owner)))
        confirmed = checked(doctor.post(appointment_path+"/confirm",json={"meetingUrl":"https://meet.example.com/test"},headers=csrf(doctor)))
        assert confirmed["status"] == "confirmed" and len(confirmed["history"]) == 4
        assert checked(owner.get(appointment_path))["meetingUrl"] == "https://meet.example.com/test"
        record_fields = {"title":"Test record","type":"Report","date":day,"consultationId":consultation_id}
        assert owner.post(API+"/medical-records",data=record_fields,files={"file":("invalid.pdf",b"invalid","application/pdf")},
                          headers=csrf(owner)).status_code == 422
        record = checked(owner.post(API+"/medical-records",data=record_fields,
                         files={"file":("test.pdf",b"%PDF-1.4\nfixture","application/pdf")},headers=csrf(owner)),201)
        record_url = API+"/medical-records/"+record["id"]
        assert doctor.get(record_url+"/download").status_code == 404
        checked(owner.post(record_url+"/actions/sharing",json={"doctorId":doctor_id,"permission":"Share","consent":True},headers=csrf(owner)))
        assert doctor.get(record_url+"/download").status_code == 200
        assert outsider.get(record_url+"/download").status_code == 404
        checked(owner.post(record_url+"/actions/sharing",json={"doctorId":doctor_id,"permission":"Revoke","consent":True},headers=csrf(owner)))
        assert doctor.get(record_url+"/download").status_code == 404
        assert checked(doctor.get(API+"/notifications/unread-count"))["count"] > 0


def test_admin_dataset_validation_reports_and_audit():
    with TestClient(app) as admin, TestClient(app) as visitor:
        administrator(admin)
        response = checked(visitor.post(API+"/contact",json={"fullName":"Test Contact","email":"contact@example.com","subject":"Test",
                           "message":"Isolated enquiry"}),201)
        enquiry = checked(admin.get(f"{API}/admin/contact-enquiries/{response['id']}"))
        assert enquiry["subject"] == "Test"
        checked(admin.patch(f"{API}/admin/contact-enquiries/{response['id']}",json={"status":"resolved"},headers=csrf(admin)))
        checked(admin.post(API+"/admin/symptoms",json={"name":"Test symptom"},headers=csrf(admin)),201)
        disease = checked(admin.post(API+"/admin/diseases",json={"name":"Test disease","symptoms":"Test symptom",
                          "clinicalReviewStatus":"Pending"},headers=csrf(admin)),201)
        assert disease["clinicalReviewStatus"] == "pending"
        record = checked(admin.post(API+"/admin/datasets",data={"name":"Isolated dataset"},
                         files={"file":("test.csv",b"Disease,Symptoms\nTest disease,Test symptom\n","text/csv")},
                         headers=csrf(admin)),201)
        result = checked(admin.post(API+"/admin/datasets/"+record["id"]+"/validate",headers=csrf(admin)))
        assert result["recordCount"] == 1 and result["validationStatus"] == "validated"
        assert admin.post(API+"/admin/models/train",json={"datasetVersion":record["version"]},headers=csrf(admin)).status_code == 422
        assert checked(admin.get(API+"/admin/model-performance"))["models"] == []
        assert admin.get(API+"/admin/reports/export",params={"type":"Consultations"}).headers["content-type"].startswith("text/csv")
        assert checked(admin.get(API+"/admin/audit-logs"))["items"]
