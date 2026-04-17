"""FastAPI entrypoint for FlowForge."""
import os
from contextlib import asynccontextmanager
from typing import Dict, Any, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from workflow.schemas import Workflow, Run
from workflow.runner import WorkflowRunner
from storage.store import Store

load_dotenv()
MOCK_MODE = os.getenv("MOCK_MODE", "true").lower() == "true"


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.store = Store()
    app.state.runner = WorkflowRunner(mock_mode=MOCK_MODE)
    yield


app = FastAPI(title="FlowForge", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class RunRequest(BaseModel):
    input: Dict[str, Any] = {}


class ApproveRequest(BaseModel):
    approved: bool
    payload: Optional[Dict[str, Any]] = None


@app.get("/")
def root():
    return {"status": "ok", "mock_mode": MOCK_MODE}


@app.post("/workflows", response_model=Workflow)
def create_workflow(wf: Workflow):
    return app.state.store.save_workflow(wf)


@app.get("/workflows/{wf_id}", response_model=Workflow)
def get_workflow(wf_id: str):
    wf = app.state.store.get_workflow(wf_id)
    if not wf:
        raise HTTPException(404, "workflow not found")
    return wf


@app.post("/workflows/{wf_id}/run", response_model=Run)
def run_workflow(wf_id: str, req: RunRequest):
    wf = app.state.store.get_workflow(wf_id)
    if not wf:
        raise HTTPException(404, "workflow not found")
    run = app.state.runner.run(wf, req.input)
    app.state.store.save_run(run)
    return run


@app.get("/runs/{run_id}", response_model=Run)
def get_run(run_id: str):
    run = app.state.store.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return run


@app.post("/runs/{run_id}/approve", response_model=Run)
def approve(run_id: str, req: ApproveRequest):
    run = app.state.store.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    if run.status != "awaiting_approval":
        raise HTTPException(400, "run is not awaiting approval")
    wf = app.state.store.get_workflow(run.workflow_id)
    run = app.state.runner.resume(wf, run, approved=req.approved, approval_payload=req.payload)
    app.state.store.save_run(run)
    return run
