import os
from functools import lru_cache

from dotenv import load_dotenv
from openai import OpenAI, AsyncOpenAI

load_dotenv()


def _load_api_key() -> str:
    """
    Return the OpenAI API key, accepting either OPENAI_API_KEY or legacy API_KEY.
    """
    api_key = os.getenv("OPENAI_API_KEY") or os.getenv("API_KEY")
    if not api_key:
        raise RuntimeError(
            "Missing OpenAI API key. Set OPENAI_API_KEY in your environment."
        )
    return api_key


@lru_cache(maxsize=1)
def get_openai_client() -> OpenAI:
    """
    Lazily construct a shared OpenAI client instance.
    """
    return OpenAI(api_key=_load_api_key())


@lru_cache(maxsize=1)
def get_async_openai_client() -> AsyncOpenAI:
    """
    Lazily construct a shared async OpenAI client instance for parallel requests.
    """
    return AsyncOpenAI(api_key=_load_api_key())


DEFAULT_OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

