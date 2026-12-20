from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.api.schemas import CaseCreate, CaseOut, RunCreate, RunOut
from app.modules.workflow import cases

router = APIRouter(tags=["cases"])

@router.post("/cases", response_model=CaseOut, status_code=201)
def create_case(body: CaseCreate, db: Session = Depends(get_db)):
    case = cases.create_case(body, session=db)
    return cases.case_status(case.id, session=db)

@router.get("/cases/{case_id}", response_model=CaseOut)
def get_case(case_id: str, db: Session = Depends(get_db)):
    return cases.case_status(case_id, session=db)

@router.post("/cases/{case_id}/run", response_model=RunOut, status_code=202)
def start_run(case_id: str, body: RunCreate, background: BackgroundTasks, db: Session = Depends(get_db)):
    run = cases.queue_run(case_id, body.from_stage, session=db)
    db.commit()
    background.add_task(cases.run_background, run.id)
    return run

@router.get("/cases/{case_id}/runs/{run_id}", response_model=RunOut)
def get_run(case_id: str, run_id: str, db: Session = Depends(get_db)):
    return cases.get_run(case_id, run_id, session=db)
