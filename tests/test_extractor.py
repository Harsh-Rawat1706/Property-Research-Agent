
from backend.services.preference_extractor import extract_preferences


def main() -> None:
    preferences = extract_preferences("I want to invest 50 lakh in Delhi.")
    print("Extracted Preferences:")
    print(preferences)
    print("\nAs Dictionary:")
    print(preferences.model_dump())


if __name__ == "__main__":
    main()
