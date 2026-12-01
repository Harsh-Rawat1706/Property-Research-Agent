
from langchain_tavily import TavilySearch
from  langchain_core.tools import tool
from dotenv import load_dotenv

load_dotenv()


# Initialize Tavily search
tavily = TavilySearch(
    max_results=5,
    topic="general"
)


@tool
def search_real_estate_information(query: str) -> str:
    """
    Search the internet for real estate related information.

    Use this tool to research property prices, locality trends,
    infrastructure projects, connectivity, employment hubs,
    and residential developments in Indian cities.
    """

    results = tavily.invoke({
        "query": query
    })

    return str(results)
