
from functools import lru_cache
from typing import Any, Callable

from langchain_groq import ChatGroq

from backend.config.settings import get_settings


@lru_cache
def _configured_llm() -> ChatGroq:
    settings = get_settings()
    settings.require_llm_configuration()
    return ChatGroq(
        model=settings.llm_model,
        api_key=settings.groq_api_key.get_secret_value(),
        temperature=0,
    )


class _LazyRunnable:
    def __init__(self, factory: Callable[[], Any]):
        self._factory = factory

    def invoke(self, *args: Any, **kwargs: Any) -> Any:
        return self._factory().invoke(*args, **kwargs)


class _LazyChatGroq:
    def invoke(self, *args: Any, **kwargs: Any) -> Any:
        return _configured_llm().invoke(*args, **kwargs)

    def with_structured_output(self, *args: Any, **kwargs: Any) -> _LazyRunnable:
        return _LazyRunnable(
            lambda: _configured_llm().with_structured_output(
                *args,
                **kwargs,
            )
        )

    def bind_tools(self, *args: Any, **kwargs: Any) -> _LazyRunnable:
        return _LazyRunnable(
            lambda: _configured_llm().bind_tools(*args, **kwargs)
        )


llm = _LazyChatGroq()
