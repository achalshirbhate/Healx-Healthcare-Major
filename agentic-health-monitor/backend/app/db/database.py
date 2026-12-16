import json
import os
from datetime import datetime
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv
from app.db.models import Base, Report

load_dotenv()
DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./reports.db')
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _ensure_columns():
    """
    Safe incremental migration.
    Adds any columns that exist in the model but are missing from the
    live SQLite table (e.g. heart_rate and spo2 added after initial deploy).
    SQLite only supports ADD COLUMN, so this is always safe to run.
    """
    required = {
        "urgency":    "ALTER TABLE reports ADD COLUMN urgency    VARCHAR(64)  NOT NULL DEFAULT 'Routine monitoring'",
        "heart_rate": "ALTER TABLE reports ADD COLUMN heart_rate INTEGER",
        "spo2":       "ALTER TABLE reports ADD COLUMN spo2       INTEGER",
    }
    with engine.connect() as conn:
        result  = conn.execute(text("PRAGMA table_info(reports)"))
        existing = {row[1] for row in result.fetchall()}
        for col, ddl in required.items():
            if col not in existing:
                conn.execute(text(ddl))
                conn.commit()
                print(f"[DB] Migration: added column '{col}' to reports table")


def init_db():
    Base.metadata.create_all(bind=engine)
    _ensure_columns()


def save_report(payload):
    session = SessionLocal()
    report = Report(
        name=payload.name,
        age=payload.age,
        gender=payload.gender,
        symptoms=payload.symptoms,
        duration=payload.duration,
        severity=payload.severity,
        history=payload.history or '',
        bp=payload.bp or '',
        sugar=payload.sugar or '',
        temperature=payload.temperature or '',
        heart_rate=getattr(payload, 'heart_rate', None),
        spo2=getattr(payload, 'spo2', None),
        follow_up_answers=json.dumps(payload.follow_up_answers),
        possible_conditions=json.dumps([cond.dict() for cond in payload.possible_conditions]),
        confidence=payload.confidence,
        risk_level=payload.risk_level,
        urgency=payload.urgency,
        explanation=payload.explanation,
        recommendation=payload.recommendation,
        created_at=datetime.utcnow(),
    )
    session.add(report)
    session.commit()
    session.refresh(report)
    session.close()
    return report


def list_reports():
    session = SessionLocal()
    try:
        reports = session.query(Report).order_by(Report.created_at.desc()).all()
        return [r.to_dict() for r in reports]
    finally:
        session.close()
