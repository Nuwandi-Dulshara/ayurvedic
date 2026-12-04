from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column as col


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Entity:
    id: Mapped[int] = col(primary_key=True)
    created_at: Mapped[datetime] = col(DateTime, default=now)
    updated_at: Mapped[datetime] = col(DateTime, default=now, onupdate=now)
    __table_args__ = {"sqlite_autoincrement": True}


def fk(table, *, nullable=False, unique=False):
    return col(ForeignKey(table + ".id", ondelete="RESTRICT"), nullable=nullable, index=True, unique=unique)


class User(Entity, Base):
    __tablename__ = "users"
    username: Mapped[str | None] = col(String(30), unique=True)
    role: Mapped[str] = col(String(16), index=True)
    email: Mapped[str] = col(String(254), unique=True)
    full_name: Mapped[str] = col(String(120))
    password_hash: Mapped[str] = col(String(255))
    status: Mapped[str] = col(String(20), default="active", index=True)


class Patient(Entity, Base):
    __tablename__ = "patients"
    user_id: Mapped[int] = fk("users", unique=True)
    details: Mapped[dict] = col(JSON)


class Doctor(Entity, Base):
    __tablename__ = "doctors"
    user_id: Mapped[int] = fk("users", unique=True)
    registration_number: Mapped[str] = col(String(80), unique=True)
    identity_number: Mapped[str] = col(String(80), unique=True)
    verification_status: Mapped[str] = col(String(32), default="pending", index=True)
    district: Mapped[str] = col(String(100), index=True)
    city: Mapped[str] = col(String(100), index=True)
    details: Mapped[dict] = col(JSON)


class DoctorQualification(Entity, Base):
    __tablename__ = "doctor_qualifications"
    doctor_id: Mapped[int] = fk("doctors")
    details: Mapped[dict] = col(JSON)


class DoctorLanguage(Entity, Base):
    __tablename__ = "doctor_languages"
    doctor_id: Mapped[int] = fk("doctors")
    name: Mapped[str] = col(String(100))


class Specialty(Entity, Base):
    __tablename__ = "specializations"
    name: Mapped[str] = col(String(150), unique=True)
    description: Mapped[str] = col(Text, default="")
    status: Mapped[str] = col(String(20), default="active")


class DoctorSpecialty(Entity, Base):
    __tablename__ = "doctor_specializations"
    doctor_id: Mapped[int] = fk("doctors")
    specialization_id: Mapped[int] = fk("specializations")
    __table_args__ = (UniqueConstraint("doctor_id", "specialization_id"), {"sqlite_autoincrement": True})


class DoctorDocument(Entity, Base):
    __tablename__ = "doctor_documents"
    doctor_id: Mapped[int] = fk("doctors")
    kind: Mapped[str] = col(String(40))
    file: Mapped[dict] = col(JSON)


class Verification(Entity, Base):
    __tablename__ = "doctor_verifications"
    doctor_id: Mapped[int] = fk("doctors")
    reviewer_id: Mapped[int | None] = fk("users", nullable=True)
    status: Mapped[str] = col(String(32))
    reason: Mapped[str] = col(Text, default="")
    evidence: Mapped[str] = col(Text, default="")


class UserSession(Entity, Base):
    __tablename__ = "user_sessions"
    user_id: Mapped[int] = fk("users")
    token_hash: Mapped[str] = col(String(64), unique=True)
    csrf_hash: Mapped[str] = col(String(64))
    expires_at: Mapped[datetime] = col(DateTime, index=True)


class ResetToken(Entity, Base):
    __tablename__ = "password_reset_tokens"
    user_id: Mapped[int] = fk("users")
    token_hash: Mapped[str] = col(String(64), unique=True)
    expires_at: Mapped[datetime] = col(DateTime)
    used: Mapped[bool] = col(Boolean, default=False)


class UserSetting(Entity, Base):
    __tablename__ = "user_settings"
    user_id: Mapped[int] = fk("users", unique=True)
    values: Mapped[dict] = col(JSON)


class Consent(Entity, Base):
    __tablename__ = "consent_records"
    user_id: Mapped[int] = fk("users")
    purpose: Mapped[str] = col(String(64))
    details: Mapped[dict] = col(JSON)


class Audit(Entity, Base):
    __tablename__ = "audit_logs"
    user_id: Mapped[int | None] = fk("users", nullable=True)
    action: Mapped[str] = col(String(100), index=True)
    resource: Mapped[str] = col(String(100))
    result: Mapped[str] = col(String(20), default="success")


class Enquiry(Entity, Base):
    __tablename__ = "contact_enquiries"
    full_name: Mapped[str] = col(String(120))
    email: Mapped[str] = col(String(254))
    subject: Mapped[str] = col(String(180))
    message: Mapped[str] = col(Text)
    status: Mapped[str] = col(String(20), default="new")


class Notification(Entity, Base):
    __tablename__ = "notifications"
    user_id: Mapped[int] = fk("users")
    title: Mapped[str] = col(String(180))
    category: Mapped[str] = col(String(50))
    read_at: Mapped[datetime | None] = col(DateTime)


class Disease(Entity, Base):
    __tablename__ = "diseases"
    name: Mapped[str] = col(String(180), unique=True)
    description: Mapped[str] = col(Text, default="")
    status: Mapped[str] = col(String(20), default="active")


class Symptom(Entity, Base):
    __tablename__ = "symptoms"
    name: Mapped[str] = col(String(180), unique=True)
    description: Mapped[str] = col(Text, default="")
    status: Mapped[str] = col(String(20), default="active")


class DiseaseSymptom(Entity, Base):
    __tablename__ = "disease_symptoms"
    disease_id: Mapped[int] = fk("diseases")
    symptom_id: Mapped[int] = fk("symptoms")
    __table_args__ = (UniqueConstraint("disease_id", "symptom_id"), {"sqlite_autoincrement": True})


class Knowledge(Entity, Base):
    __tablename__ = "ayurvedic_knowledge"
    disease_id: Mapped[int] = fk("diseases")
    specialization_id: Mapped[int | None] = fk("specializations", nullable=True)
    reviewer_id: Mapped[int | None] = fk("users", nullable=True)
    review_status: Mapped[str] = col(String(25), default="pending")
    source: Mapped[str] = col(Text, default="")
    content: Mapped[dict] = col(JSON, default=dict)


class Dataset(Entity, Base):
    __tablename__ = "datasets"
    name: Mapped[str] = col(String(160))
    version: Mapped[str] = col(String(80))
    file: Mapped[dict] = col(JSON)
    report: Mapped[dict] = col(JSON, default=dict)
    validation_status: Mapped[str] = col(String(32), default="pending")
    review_status: Mapped[str] = col(String(32), default="pending")
    __table_args__ = (UniqueConstraint("name", "version"), {"sqlite_autoincrement": True})


class Model(Entity, Base):
    __tablename__ = "ml_models"
    name: Mapped[str] = col(String(120))
    version: Mapped[str] = col(String(80))
    dataset_id: Mapped[int] = fk("datasets")
    metadata_json: Mapped[dict] = col(JSON)
    evaluation_status: Mapped[str] = col(String(30))
    active: Mapped[bool] = col(Boolean, default=False)
    __table_args__ = (UniqueConstraint("name", "version"), {"sqlite_autoincrement": True})


class ModelMetric(Entity, Base):
    __tablename__ = "model_metrics"
    model_id: Mapped[int] = fk("ml_models", unique=True)
    metrics: Mapped[dict] = col(JSON)


class TrainingJob(Entity, Base):
    __tablename__ = "training_jobs"
    dataset_id: Mapped[int] = fk("datasets")
    requested_by: Mapped[int] = fk("users")
    status: Mapped[str] = col(String(30))
    details: Mapped[dict] = col(JSON)


class Assessment(Entity, Base):
    __tablename__ = "health_assessments"
    patient_id: Mapped[int] = fk("users")
    consent_id: Mapped[int] = fk("consent_records")
    inputs: Mapped[dict] = col(JSON)


class Prediction(Entity, Base):
    __tablename__ = "predictions"
    assessment_id: Mapped[int] = fk("health_assessments", unique=True)
    patient_id: Mapped[int] = fk("users")
    model_id: Mapped[int | None] = fk("ml_models", nullable=True)
    status: Mapped[str] = col(String(40))
    result: Mapped[dict] = col(JSON, default=dict)


class ModelPrediction(Entity, Base):
    __tablename__ = "model_predictions"
    prediction_id: Mapped[int] = fk("predictions")
    model_id: Mapped[int] = fk("ml_models")
    result: Mapped[dict] = col(JSON)


class Consultation(Entity, Base):
    __tablename__ = "consultation_requests"
    patient_id: Mapped[int] = fk("users")
    doctor_id: Mapped[int] = fk("users")
    prediction_id: Mapped[int | None] = fk("predictions", nullable=True)
    consent_id: Mapped[int | None] = fk("consent_records", nullable=True)
    status: Mapped[str] = col(String(24), default="pending", index=True)
    details: Mapped[dict] = col(JSON)


class Conversation(Entity, Base):
    __tablename__ = "conversations"
    consultation_id: Mapped[int] = fk("consultation_requests", unique=True)


class Message(Entity, Base):
    __tablename__ = "messages"
    conversation_id: Mapped[int] = fk("conversations")
    sender_id: Mapped[int] = fk("users")
    text: Mapped[str] = col(Text)
    read_at: Mapped[datetime | None] = col(DateTime)


class Attachment(Entity, Base):
    __tablename__ = "message_attachments"
    message_id: Mapped[int] = fk("messages")
    file: Mapped[dict] = col(JSON)


class Availability(Entity, Base):
    __tablename__ = "doctor_availability"
    doctor_id: Mapped[int] = fk("users")
    date: Mapped[str | None] = col(String(10), index=True)
    weekday: Mapped[str] = col(String(12), default="")
    start: Mapped[str] = col(String(5), default="")
    end: Mapped[str] = col(String(5), default="")
    duration: Mapped[int] = col(Integer, default=0)
    consultation_type: Mapped[str] = col(String(20), default="")
    status: Mapped[str] = col(String(20), default="available")


class Appointment(Entity, Base):
    __tablename__ = "appointments"
    consultation_id: Mapped[int] = fk("consultation_requests")
    patient_id: Mapped[int] = fk("users")
    doctor_id: Mapped[int] = fk("users")
    requested_by: Mapped[int] = fk("users")
    date: Mapped[str] = col(String(10), index=True)
    time: Mapped[str] = col(String(5))
    duration: Mapped[int] = col(Integer)
    status: Mapped[str] = col(String(24), default="requested", index=True)
    details: Mapped[dict] = col(JSON)


class AppointmentHistory(Entity, Base):
    __tablename__ = "appointment_history"
    appointment_id: Mapped[int] = fk("appointments")
    actor_id: Mapped[int] = fk("users")
    status: Mapped[str] = col(String(24))
    details: Mapped[dict] = col(JSON)


class MedicalRecord(Entity, Base):
    __tablename__ = "medical_records"
    patient_id: Mapped[int] = fk("users")
    consultation_id: Mapped[int | None] = fk("consultation_requests", nullable=True)
    file: Mapped[dict] = col(JSON)
    details: Mapped[dict] = col(JSON)
    archived: Mapped[bool] = col(Boolean, default=False)


class RecordShare(Entity, Base):
    __tablename__ = "medical_record_shares"
    record_id: Mapped[int] = fk("medical_records")
    doctor_id: Mapped[int] = fk("users")
    consent_id: Mapped[int] = fk("consent_records")
    active: Mapped[bool] = col(Boolean, default=True)
    __table_args__ = (UniqueConstraint("record_id", "doctor_id"), {"sqlite_autoincrement": True})


class ClinicalNote(Entity, Base):
    __tablename__ = "clinical_notes"
    consultation_id: Mapped[int] = fk("consultation_requests")
    doctor_id: Mapped[int] = fk("users")
    patient_id: Mapped[int] = fk("users")
    details: Mapped[dict] = col(JSON)
