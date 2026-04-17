"""Storage — SQLAlchemy. SQLite by default in mock mode, PostgreSQL via DATABASE_URL."""
import os
import json
from typing import Dict, List, Optional

from sqlalchemy import create_engine, Column, String, Text, DateTime
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime

from workflow.schemas import Workflow, Run

Base = declarative_base()


class WorkflowRow(Base):
    __tablename__ = "workflows"
    id = Column(String, primary_key=True)
    name = Column(String)
    definition = Column(Text)  # JSON
    created_at = Column(DateTime, default=datetime.utcnow)


class RunRow(Base):
    __tablename__ = "runs"
    id = Column(String, primary_key=True)
    workflow_id = Column(String)
    state = Column(Text)  # JSON
    created_at = Column(DateTime, default=datetime.utcnow)


def _engine():
    url = os.getenv("DATABASE_URL") or "sqlite:///./flowforge.db"
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args)


class Store:
    def __init__(self):
        self.engine = _engine()
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)

    def save_workflow(self, wf: Workflow) -> Workflow:
        import uuid
        if not wf.id:
            wf.id = str(uuid.uuid4())
        with self.Session() as s:
            row = WorkflowRow(id=wf.id, name=wf.name, definition=wf.model_dump_json())
            s.merge(row)
            s.commit()
        return wf

    def get_workflow(self, wf_id: str) -> Optional[Workflow]:
        with self.Session() as s:
            row = s.get(WorkflowRow, wf_id)
            if not row:
                return None
            return Workflow.model_validate_json(row.definition)

    def save_run(self, run: Run) -> Run:
        with self.Session() as s:
            row = RunRow(id=run.id, workflow_id=run.workflow_id, state=run.model_dump_json())
            s.merge(row)
            s.commit()
        return run

    def get_run(self, run_id: str) -> Optional[Run]:
        with self.Session() as s:
            row = s.get(RunRow, run_id)
            if not row:
                return None
            return Run.model_validate_json(row.state)
