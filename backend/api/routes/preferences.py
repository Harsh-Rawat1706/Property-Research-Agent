import logging
import time

from fastapi import APIRouter, Depends, HTTPException

from backend.api.dependencies import get_current_user, get_store
from backend.api.schemas import PreferencesResponse
from backend.db.models import User
from backend.schemas.preferences import InvestmentPreferences


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/preferences", tags=["preferences"])


def _retry_store_operation(operation):
    last_error = None
    for attempt in range(3):
        try:
            return operation()
        except Exception as error:
            last_error = error
            error_text = f"{type(error).__name__}: {error}".lower()
            if not any(marker in error_text for marker in ("operational", "connection", "closed", "ssl")):
                raise
            if attempt < 2:
                time.sleep(0.5 * (attempt + 1))
    raise last_error


def _read_preferences(user_id: str, store) -> PreferencesResponse:
    namespace = ("users", user_id, "investment_preferences")
    try:
        item = _retry_store_operation(
            lambda: store.get(namespace, "profile")
        )
        if item is None:
            raise HTTPException(
                status_code=404,
                detail="Saved preferences were not found.",
            )
        preferences = InvestmentPreferences.model_validate(item.value)
        return PreferencesResponse(
            user_id=user_id,
            preferences=preferences.model_dump(mode="json"),
        )
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Could not retrieve preferences.")
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve preferences. Check server logs for details.",
        ) from error


@router.get("/me", response_model=PreferencesResponse)
def get_current_preferences(
    current_user: User = Depends(get_current_user),
    store=Depends(get_store),
) -> PreferencesResponse:
    return _read_preferences(str(current_user.id), store)


def _write_preferences(
    user_id: str,
    preferences: InvestmentPreferences,
    store,
    *,
    create_only: bool,
) -> PreferencesResponse:
    namespace = ("users", user_id, "investment_preferences")
    try:
        if create_only:
            item = _retry_store_operation(
                lambda: store.get(namespace, "profile")
            )
            if item is not None:
                raise HTTPException(
                    status_code=409,
                    detail="Saved preferences already exist. Use PUT to replace them.",
                )

        preference_data = preferences.model_dump(mode="json")
        _retry_store_operation(
            lambda: store.put(namespace, "profile", preference_data)
        )
        return PreferencesResponse(
            user_id=user_id,
            preferences=preference_data,
        )
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Could not save preferences.")
        raise HTTPException(
            status_code=500,
            detail="Could not save preferences. Check server logs for details.",
        ) from error


@router.post(
    "/me",
    response_model=PreferencesResponse,
    status_code=201,
)
def create_current_preferences(
    preferences: InvestmentPreferences,
    current_user: User = Depends(get_current_user),
    store=Depends(get_store),
) -> PreferencesResponse:
    return _write_preferences(
        str(current_user.id),
        preferences,
        store,
        create_only=True,
    )


@router.put("/me", response_model=PreferencesResponse)
def replace_current_preferences(
    preferences: InvestmentPreferences,
    current_user: User = Depends(get_current_user),
    store=Depends(get_store),
) -> PreferencesResponse:
    return _write_preferences(
        str(current_user.id),
        preferences,
        store,
        create_only=False,
    )


@router.get("/{user_id}", response_model=PreferencesResponse)
def get_preferences(
    user_id: str,
    current_user: User = Depends(get_current_user),
    store=Depends(get_store),
) -> PreferencesResponse:
    if user_id != str(current_user.id):
        raise HTTPException(
            status_code=404,
            detail="Saved preferences were not found.",
        )
    return _read_preferences(str(current_user.id), store)
