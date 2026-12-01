import logging
import time
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from langchain_core.messages import HumanMessage
from langgraph.types import Command
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from backend.api.dependencies import (
    get_current_user,
    get_db,
    get_graph,
)
from backend.api.schemas import (
    ResearchResponse,
    ResearchSessionDetailResponse,
    ResearchSessionListResponse,
    ResumeClarificationRequest,
    StartResearchRequest,
)
from backend.db.models import ResearchSession, User
from backend.schemas.research_session import (
    CreateResearchSessionRequest,
    GenerateResearchRequest,
    ResearchSessionHistoryItem,
    ResearchSessionResponse,
)


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/research", tags=["research"])


TRANSIENT_DATABASE_ERRORS = (
    "operational",
    "connection",
    "closed",
    "ssl",
)


def _retry_database_operation(operation, *, attempts: int = 3):
    last_error = None
    for attempt in range(attempts):
        try:
            return operation()
        except Exception as error:
            last_error = error
            error_text = f"{type(error).__name__}: {error}".lower()
            if not any(marker in error_text for marker in TRANSIENT_DATABASE_ERRORS):
                raise
            if attempt + 1 < attempts:
                time.sleep(0.5 * (attempt + 1))
    raise last_error


def _dump(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return jsonable_encoder(value)


def _response_from_state(
    thread_id: str,
    state: dict[str, Any],
) -> ResearchResponse:
    interrupts = state.get("__interrupt__", ())
    interrupt_value = interrupts[0].value if interrupts else None
    status = state.get("status", "running")
    if interrupt_value is not None:
        status = "needs_clarification"

    errors = [
        "One or more research tasks failed."
    ] if any(
        result.status == "failed"
        for result in state.get("research_results", [])
    ) else []

    return ResearchResponse(
        thread_id=thread_id,
        status=status,
        message=(
            interrupt_value.get("message")
            if isinstance(interrupt_value, dict)
            else None
        ),
        preferences=_dump(state["preferences"])
        if state.get("preferences") is not None
        else None,
        missing_fields=state.get("missing_fields", []),
        locality_rankings=state.get("locality_rankings"),
        report=_dump(state["report"])
        if state.get("report") is not None
        else None,
        errors=errors,
    )


def _config(thread_id: str, user: User) -> dict[str, Any]:
    return {
        "configurable": {
            "thread_id": thread_id,
            "user_id": str(user.id),
        }
    }


def _get_owned_session(
    db: Session,
    thread_id: str,
    current_user: User,
) -> ResearchSession:
    session = db.scalar(
        select(ResearchSession).where(
            ResearchSession.thread_id == thread_id,
            ResearchSession.user_id == current_user.id,
        )
    )
    if session is None:
        raise HTTPException(
            status_code=404,
            detail="Research session was not found.",
        )
    return session


def _verify_checkpoint_owner(snapshot: Any, current_user: User) -> None:
    values = getattr(snapshot, "values", {}) or {}
    checkpoint_user_id = values.get("user_id")
    if (
        checkpoint_user_id is not None
        and str(checkpoint_user_id) != str(current_user.id)
    ):
        raise HTTPException(
            status_code=404,
            detail="Research session was not found.",
        )


def _assert_owned_checkpoint(
    session: ResearchSession,
    current_user: User,
    graph: Any,
) -> None:
    try:
        snapshot = _retry_database_operation(
            lambda: graph.get_state(_config(session.thread_id, current_user))
        )
    except Exception as error:
        logger.exception(
            "Could not verify owned research thread %s",
            session.thread_id,
        )
        raise HTTPException(
            status_code=502,
            detail="Could not read research state.",
        ) from error
    if not snapshot.values:
        raise HTTPException(
            status_code=404,
            detail="Research session was not found.",
        )
    _verify_checkpoint_owner(snapshot, current_user)


def _session_response(session: ResearchSession) -> ResearchSessionResponse:
    return ResearchSessionResponse(
        session_id=session.id,
        thread_id=session.thread_id,
        user_id=session.user_id,
        title=session.title,
        status=session.status,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def _run_generation(
    *,
    session: ResearchSession,
    query: str,
    current_user: User,
    db: Session,
    graph: Any,
) -> ResearchResponse:
    try:
        state = _retry_database_operation(
            lambda: graph.invoke(
                {
                "user_id": str(current_user.id),
                "user_query": query,
                "messages": [HumanMessage(content=query)],
                "errors": [],
                "status": "started",
                },
                config=_config(session.thread_id, current_user),
            )
        )
    except Exception as error:
        session.status = "failed"
        db.commit()
        logger.exception(
            "Research workflow failed for owned thread %s",
            session.thread_id,
        )
        raise HTTPException(
            status_code=502,
            detail="Research workflow failed.",
        ) from error

    session.status = state.get("status") or "running"
    db.commit()
    return _response_from_state(session.thread_id, state)


def _resume_research(
    *,
    session: ResearchSession,
    answer: str,
    current_user: User,
    db: Session,
    graph: Any,
) -> ResearchResponse:
    config = _config(session.thread_id, current_user)
    try:
        snapshot = _retry_database_operation(
            lambda: graph.get_state(config)
        )
        if not snapshot.values:
            raise HTTPException(
                status_code=404,
                detail="Research session was not found.",
            )
        _verify_checkpoint_owner(snapshot, current_user)
        has_pending_interrupt = bool(
            snapshot.values.get("__interrupt__")
            or any(
                task.interrupts
                for task in getattr(snapshot, "tasks", ())
            )
        )
        if not has_pending_interrupt:
            raise HTTPException(
                status_code=409,
                detail="Research session is not waiting for clarification.",
            )
        state = _retry_database_operation(
            lambda: graph.invoke(Command(resume=answer), config=config)
        )
    except HTTPException:
        raise
    except Exception as error:
        logger.exception(
            "Research resume failed for owned thread %s",
            session.thread_id,
        )
        raise HTTPException(
            status_code=502,
            detail="Could not resume research.",
        ) from error

    session.status = state.get("status") or "running"
    db.commit()
    return _response_from_state(session.thread_id, state)


def _read_research_state(
    session: ResearchSession,
    current_user: User,
    graph: Any,
) -> tuple[Any, ResearchResponse | None]:
    snapshot = _retry_database_operation(
        lambda: graph.get_state(_config(session.thread_id, current_user))
    )
    _verify_checkpoint_owner(snapshot, current_user)
    if not snapshot.values:
        return snapshot, None

    state = dict(snapshot.values)
    if snapshot.tasks and any(task.interrupts for task in snapshot.tasks):
        state["__interrupt__"] = [
            interrupt
            for task in snapshot.tasks
            for interrupt in task.interrupts
        ]
    return snapshot, _response_from_state(session.thread_id, state)


@router.post("/sessions", response_model=ResearchSessionResponse, status_code=201)
def create_research_session(
    payload: CreateResearchSessionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    graph=Depends(get_graph),
) -> ResearchSessionResponse:
    thread_id = str(uuid4())
    session = ResearchSession(
        user_id=current_user.id,
        thread_id=thread_id,
        title=payload.title.strip() if payload.title else None,
        status="created",
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    try:
        _retry_database_operation(
            lambda: graph.update_state(
                _config(thread_id, current_user),
                {
                    "user_id": str(current_user.id),
                    "status": "created",
                    "messages": [],
                    "errors": [],
                },
            )
        )
    except Exception as error:
        db.delete(session)
        db.commit()
        logger.exception(
            "Could not initialize research thread %s",
            thread_id,
        )
        raise HTTPException(
            status_code=502,
            detail="Could not initialize the research session.",
        ) from error
    return _session_response(session)


@router.get("/sessions", response_model=ResearchSessionListResponse)
def list_research_sessions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchSessionListResponse:
    ownership_filter = ResearchSession.user_id == current_user.id
    total = db.scalar(
        select(func.count(ResearchSession.id)).where(ownership_filter)
    ) or 0
    sessions = db.scalars(
        select(ResearchSession)
        .where(ownership_filter)
        .order_by(
            desc(ResearchSession.created_at),
            desc(ResearchSession.id),
        )
        .offset(offset)
        .limit(limit)
    ).all()
    return ResearchSessionListResponse(
        items=[
            ResearchSessionHistoryItem(
                session_id=session.id,
                thread_id=session.thread_id,
                title=session.title,
                status=session.status,
                created_at=session.created_at,
                updated_at=session.updated_at,
            )
            for session in sessions
        ],
        limit=limit,
        offset=offset,
        total=total,
    )


@router.post(
    "/sessions/{thread_id}/generate",
    response_model=ResearchResponse,
)
def generate_research(
    thread_id: str,
    payload: GenerateResearchRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchResponse:
    session = _get_owned_session(db, thread_id, current_user)
    if session.status != "created":
        raise HTTPException(
            status_code=409,
            detail="Research has already started for this session.",
        )
    graph = get_graph(request)
    _assert_owned_checkpoint(session, current_user, graph)
    return _run_generation(
        session=session,
        query=payload.query,
        current_user=current_user,
        db=db,
        graph=graph,
    )


@router.post(
    "/sessions/{thread_id}/resume",
    response_model=ResearchResponse,
)
def resume_session_research(
    thread_id: str,
    payload: ResumeClarificationRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchResponse:
    session = _get_owned_session(db, thread_id, current_user)
    graph = get_graph(request)
    return _resume_research(
        session=session,
        answer=payload.answer,
        current_user=current_user,
        db=db,
        graph=graph,
    )


@router.get(
    "/sessions/{thread_id}",
    response_model=ResearchSessionDetailResponse,
)
def get_research_session(
    thread_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchSessionDetailResponse:
    session = _get_owned_session(db, thread_id, current_user)
    graph = get_graph(request)
    try:
        _, research = _read_research_state(session, current_user, graph)
    except HTTPException:
        raise
    except Exception as error:
        logger.exception(
            "Could not read owned research thread %s",
            thread_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Could not read research state.",
        ) from error

    return ResearchSessionDetailResponse(
        **_session_response(session).model_dump(),
        research=research,
    )


@router.delete("/sessions/{thread_id}")
def delete_research_session(
    thread_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    session = _get_owned_session(db, thread_id, current_user)
    checkpointer = getattr(request.app.state, "checkpointer", None)
    if checkpointer is None:
        raise HTTPException(
            status_code=503,
            detail="Research persistence is unavailable.",
        )
    try:
        checkpointer.delete_thread(session.thread_id)
        db.delete(session)
        db.commit()
    except Exception as error:
        db.rollback()
        logger.exception(
            "Could not delete owned research thread %s",
            thread_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Could not delete research session.",
        ) from error
    return {"thread_id": thread_id, "status": "deleted"}


# Backwards-compatible paths remain protected and require an owned session.
@router.post("", response_model=ResearchResponse)
def start_research(
    payload: StartResearchRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchResponse:
    session = _get_owned_session(db, payload.thread_id, current_user)
    if session.status != "created":
        raise HTTPException(
            status_code=409,
            detail="Research has already started for this session.",
        )
    graph = get_graph(request)
    _assert_owned_checkpoint(session, current_user, graph)
    return _run_generation(
        session=session,
        query=payload.query,
        current_user=current_user,
        db=db,
        graph=graph,
    )


@router.post("/{thread_id}/resume", response_model=ResearchResponse)
def resume_research(
    thread_id: str,
    payload: ResumeClarificationRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchResponse:
    session = _get_owned_session(db, thread_id, current_user)
    graph = get_graph(request)
    return _resume_research(
        session=session,
        answer=payload.answer,
        current_user=current_user,
        db=db,
        graph=graph,
    )


@router.get("/{thread_id}", response_model=ResearchResponse)
def get_research_result(
    thread_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResearchResponse:
    session = _get_owned_session(db, thread_id, current_user)
    graph = get_graph(request)
    try:
        _, research = _read_research_state(session, current_user, graph)
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Could not read owned research thread %s", thread_id)
        raise HTTPException(
            status_code=500,
            detail="Could not read research state.",
        ) from error

    if research is None:
        raise HTTPException(
            status_code=404,
            detail="Research state was not found.",
        )
    return research
