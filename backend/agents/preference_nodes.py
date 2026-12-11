
from backend.agents.state import EstateIQState

from backend.services.preference_extractor import extract_preferences
from backend.services.completeness_checker import check_completeness
from backend.schemas.preferences import PreferenceExtraction

from langchain_core.messages import HumanMessage
from langgraph.types import interrupt
from langgraph.config import get_store


def preference_extraction_node(state: EstateIQState):

    print("\n[Node] Extracting preferences...")

    # 1. Identify user
    user_id = state.get("user_id")

    if not user_id:
        raise ValueError("user_id is required for memory retrieval")

    # 2. Retrieve saved preferences from Neon
    store = get_store()

    namespace = (
        "users",
        user_id,
        "investment_preferences"
    )

    saved_memory = store.get(namespace, "profile")

    old_preferences = (
        saved_memory.value if saved_memory else {}
    )

    print("Previous memory found:", bool(saved_memory))

    # 3. Retrieve previously extracted preferences
    previous_extraction = state.get("extracted_preferences")

    if previous_extraction:
        if isinstance(previous_extraction, PreferenceExtraction):
            previous_preferences = (
                previous_extraction.model_dump(exclude_none=True)
            )
        else:
            previous_preferences = previous_extraction
    else:
        previous_preferences = {}

    # 4. Identify current user input
    clarification_answer = state.get("clarification_answer")

    if clarification_answer:

        if isinstance(clarification_answer, dict):
            current_query = str(
                clarification_answer.get("answer", "")
            ).strip()
        else:
            current_query = str(clarification_answer).strip()

    else:
        current_query = ""

        messages = state.get("messages", [])

        for message in reversed(messages):
            if (
                isinstance(message, HumanMessage)
                and isinstance(message.content, str)
            ):
                current_query = message.content.strip()
                break

        if not current_query:
            current_query = state.get("user_query", "").strip()

    if not current_query:
        raise ValueError("Current user input is missing!")

    print("Current input:", current_query)

    # 5. Extract only current input
    extracted = extract_preferences(current_query)

    new_preferences = extracted.model_dump(
        exclude_none=True
    )
    if not previous_preferences and extracted.preferred_localities is None:
        new_preferences["preferred_localities"] = []

    # 6. Merge all three sources
    merged_preferences = {
        **old_preferences,
        **previous_preferences,
        **new_preferences
    }

    # 7. Validate merged preferences
    merged = PreferenceExtraction.model_validate(
        merged_preferences
    )

    print("Preferences merged successfully!")

    return {
        "extracted_preferences": merged,
        "user_query": current_query,
        "clarification_answer": None
    }
# NODE 2: Check completeness and save valid preferences
def completeness_node(state: EstateIQState):

    print("\n[Node] Checking preference completeness...")

    extracted = state["extracted_preferences"]

    validation = check_completeness(extracted)

    if not validation["is_complete"]:

        print("Some required preferences are missing!")

        return {
            "status": "needs_clarification",
            "missing_fields": validation["missing_fields"]
        }

    preferences = validation["preferences"]

    # Save updated preferences to long-term memory
    store = get_store()

    namespace = (
        "users",
        state["user_id"],
        "investment_preferences"
    )

    store.put(
        namespace,
        "profile",
        preferences.model_dump()
    )

    print("Updated preferences saved to Neon!")

    return {
        "status": "ready_for_research",
        "preferences": preferences,
        "missing_fields": []
    }


# NODE 3: Ask user for missing information
def clarification_node(state: EstateIQState):

    print("\n[Node] Waiting for user clarification...")

    missing_fields = state["missing_fields"]

    answer = interrupt({
        "message": (
            state.get("clarification_message")
            or "Please provide the missing investment preferences."
        ),
        "missing_fields": missing_fields
    })

    print("\nUser clarification received:", answer)

    return {
        "clarification_answer": answer,
        "clarification_message": None,
        "messages": [
            HumanMessage(content=str(answer))
        ]
    }
