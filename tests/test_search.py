
from backend.tools.search_tool import search_real_estate_information


def main() -> None:
    print("Tool Name:", search_real_estate_information.name)

    print("\nTool Description:")
    print(search_real_estate_information.description)

    print("\nTool Arguments:")
    print(search_real_estate_information.args)

    print("\nExecuting Tool...\n")

    result = search_real_estate_information.invoke({
        "query": "Upcoming infrastructure projects in Dwarka Delhi"
    })
    print(result)


if __name__ == "__main__":
    main()
