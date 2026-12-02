# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# ABOUTME: HTTP client for the Gaspatchio knowledge API.
# ABOUTME: Handles docs and knowledge search requests.
"""HTTP client for Gaspatchio knowledge API."""

import os
import re
import typing

import httpx
from loguru import logger

from gaspatchio._version import package_version

from .models import (
    DocsAnswerResponse,
    DocsSearchResponse,
    HTTPValidationError,
    KnowledgeAnswerResponse,
    KnowledgeSearchResponse,
)


class APIConnectionError(Exception):
    """Raised when the API is unavailable or returns an error.

    ``status_code`` carries the HTTP status when the API answered with an
    error, and is ``None`` when no response arrived at all (connection
    refused, timeout). Callers use the distinction to tell "this endpoint
    is failing" from "the whole API is unreachable".
    """

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        """Store the message and the HTTP status, if a response arrived."""
        super().__init__(message)
        self.status_code = status_code


def knowledge_filters(
    *,
    tags: list[str] | None,
    jurisdiction: str | None,
    doc_type: str | None,
) -> dict[str, str | list[str]]:
    """Spell knowledge filters the way the index stores them: in lower case.

    The index keeps every tag, jurisdiction and document type in lower case
    and matches them exactly, so ``IFRS17`` matched nothing where ``ifrs17``
    matched. Case carries no meaning in these values; their spelling does,
    and that is left exactly as given.

    Returns:
        The filters given, lower-cased, keyed as the request payload names
        them. A filter not given is left out.

    """
    filters: dict[str, str | list[str]] = {}
    if tags is not None:
        filters["tags"] = [tag.lower() for tag in tags]
    if jurisdiction is not None:
        filters["jurisdiction"] = jurisdiction.lower()
    if doc_type is not None:
        filters["doc_type"] = doc_type.lower()
    return filters


# The shape of a version the docs index can be asked for. Anything else -- an
# uninstalled checkout's "unknown", a local build tag with a space -- is left
# out of the request, and the server answers with its newest release's docs.
_DOCS_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")


def _docs_payload(
    query: str,
    limit: int,
    search_type: str,
    content_type: list[str] | None,
    version: str | None,
) -> dict[str, typing.Any]:
    """Build the request body a docs search and a docs answer share.

    ``content_type`` is sent only when given, and the docs version only when
    ``docs_version`` names one.
    """
    payload: dict[str, typing.Any] = {
        "query": query,
        "limit": limit,
        "search_type": search_type,
    }
    if content_type is not None:
        payload["content_type"] = content_type
    if (wanted := docs_version(version)) is not None:
        payload["version"] = wanted
    return payload


def docs_version(version: str | None = None) -> str | None:
    """Return the gaspatchio version whose docs a request asks for.

    ``version`` when given, else the installed gaspatchio's version, so an
    install is answered with the docs for the API it has. ``None`` when that
    is not a version the docs index could hold.

    Args:
        version: A version to ask for instead of the installed one.

    Returns:
        The version to send, or ``None`` to send none.

    Examples:
        >>> docs_version("0.9.0")
        '0.9.0'
        >>> docs_version("unknown") is None
        True

    """
    wanted = version if version is not None else package_version()
    if wanted == "unknown" or not _DOCS_VERSION.match(wanted):
        return None
    return wanted


class KnowledgeAPIClient:
    """Client for the Gaspatchio knowledge API.

    Handles searching framework documentation and actuarial knowledge bases.
    """

    DEFAULT_BASE_URL = "https://gaspatchio-mix.fly.dev"
    DEFAULT_TIMEOUT = 30.0
    HTTP_ERROR_THRESHOLD = 400
    HTTP_VALIDATION_ERROR = 422

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        """Initialize the API client.

        Args:
            base_url: API base URL. Defaults to GASPATCHIO_API_URL env var
                or https://gaspatchio-mix.fly.dev
            timeout: Request timeout in seconds.

        """
        self.base_url = base_url or os.environ.get(
            "GASPATCHIO_API_URL", self.DEFAULT_BASE_URL
        )
        self.timeout = timeout
        self._client = httpx.Client(timeout=timeout)

    def _raise_connection_error(self, e: httpx.ConnectError) -> typing.NoReturn:
        """Raise connection error with formatted message."""
        msg = (
            f"API unavailable: Could not connect to {self.base_url}. The query was "
            "not at fault: check the network, then run the same command again."
        )
        raise APIConnectionError(msg) from e

    def _raise_timeout_error(self, e: httpx.TimeoutException) -> typing.NoReturn:
        """Raise timeout error with formatted message."""
        msg = (
            f"API unavailable: Request to {self.base_url} timed out after "
            f"{self.timeout:g} s. The query was not at fault: run the same command "
            "again."
        )
        raise APIConnectionError(msg) from e

    def _raise_http_error(self, response: httpx.Response) -> typing.NoReturn:
        """Raise HTTP error with formatted message."""
        # Try to parse validation error first (422)
        if response.status_code == self.HTTP_VALIDATION_ERROR:
            self._raise_validation_error(response)
        else:
            self._raise_generic_error(response.status_code, response.text)
        msg = "Unreachable"
        raise AssertionError(msg)

    def _raise_validation_error(self, response: httpx.Response) -> typing.NoReturn:
        """Parse validation error and raise with formatted message."""
        try:
            error_data = response.json()
            error = HTTPValidationError.model_validate(error_data)
            messages = [f"{d.msg} at {d.loc}" for d in error.detail]
            msg = f"API validation error: {'; '.join(messages)}"
        except Exception:  # noqa: BLE001
            msg = f"API validation error: {response.text}"
        raise APIConnectionError(msg, status_code=response.status_code) from None

    def _raise_generic_error(self, status_code: int, text: str) -> typing.NoReturn:
        """Raise error with generic error message."""
        msg = f"API error: {status_code} - {text}"
        raise APIConnectionError(msg, status_code=status_code) from None

    def _post(
        self,
        endpoint: str,
        payload: dict[str, typing.Any],
    ) -> object:
        """Make a POST request to the API.

        Args:
            endpoint: API endpoint path (e.g., "/api/v1/docs/search").
            payload: Request payload.

        Returns:
            Parsed JSON response, whatever its shape: each caller validates it
            against the response model it expects.

        Raises:
            APIConnectionError: If the API is unavailable or returns an error.

        """
        url = f"{self.base_url}{endpoint}"
        logger.debug(f"API request: POST {url}")

        try:
            response = self._client.post(url, json=payload)
        except httpx.ConnectError as e:
            self._raise_connection_error(e)
        except httpx.TimeoutException as e:
            self._raise_timeout_error(e)

        if response.status_code >= self.HTTP_ERROR_THRESHOLD:
            self._raise_http_error(response)

        return response.json()

    def search_docs(
        self,
        query: str,
        *,
        limit: int = 10,
        search_type: str = "hybrid",
        content_type: list[str] | None = None,
        version: str | None = None,
    ) -> DocsSearchResponse:
        """Search Gaspatchio framework documentation.

        Args:
            query: Search query - can be keywords or a question.
            limit: Maximum number of results to return.
            search_type: Search method - "hybrid", "semantic", or "keyword".
            content_type: Filter by content types (e.g., ["code", "docstring"]).
            version: Gaspatchio version whose docs to search; the installed
                version by default. The response's ``version`` says which
                docs were searched, and ``version_note`` why when they differ.

        Returns:
            DocsSearchResponse with search results.

        Raises:
            APIConnectionError: If the API is unavailable.

        """
        payload = _docs_payload(query, limit, search_type, content_type, version)
        data = self._post("/api/v1/docs/search", payload)
        return DocsSearchResponse.model_validate(data)

    def answer_docs(
        self,
        query: str,
        *,
        limit: int = 5,
        search_type: str = "hybrid",
        content_type: list[str] | None = None,
        version: str | None = None,
    ) -> DocsAnswerResponse:
        """Get a generated answer from Gaspatchio documentation.

        Args:
            query: Question to answer.
            limit: Number of sources to use for generation.
            search_type: Search method - "hybrid", "semantic", or "keyword".
            content_type: Filter by content types (e.g., ["code", "docstring"]).
            version: Gaspatchio version whose docs to draw on, as for
                ``search_docs``.

        Returns:
            DocsAnswerResponse with generated answer and sources.

        Raises:
            APIConnectionError: If the API is unavailable.

        """
        payload = _docs_payload(query, limit, search_type, content_type, version)
        data = self._post("/api/v1/docs/answer", payload)
        return DocsAnswerResponse.model_validate(data)

    def search_knowledge(  # noqa: PLR0913
        self,
        query: str,
        *,
        limit: int = 10,
        search_type: str = "hybrid",
        retrieval_mode: str = "chunks",
        tags: list[str] | None = None,
        jurisdiction: str | None = None,
        doc_type: str | None = None,
    ) -> KnowledgeSearchResponse:
        """Search actuarial knowledge base.

        Args:
            query: Search query - can be keywords or a question.
            limit: Maximum number of results to return.
            search_type: Search method - "hybrid", "semantic", or "keyword".
            retrieval_mode: How to retrieve results - "summaries", "chunks",
                or "hierarchical".
            tags: Filter by tags (e.g., ["ifrs17", "reserve"]); a result
                carrying any one of them matches. Sent in lower case.
            jurisdiction: Filter by jurisdiction (e.g., "us", "eu"). Sent in
                lower case.
            doc_type: Filter by document type (e.g., "standard"). Sent in
                lower case.

        Returns:
            KnowledgeSearchResponse with search results.

        Raises:
            APIConnectionError: If the API is unavailable.

        """
        payload: dict[str, typing.Any] = {
            "query": query,
            "limit": limit,
            "search_type": search_type,
            "retrieval_mode": retrieval_mode,
            **knowledge_filters(
                tags=tags, jurisdiction=jurisdiction, doc_type=doc_type
            ),
        }

        data = self._post("/api/v1/knowledge/search", payload)
        return KnowledgeSearchResponse.model_validate(data)

    def answer_knowledge(  # noqa: PLR0913
        self,
        query: str,
        *,
        limit: int = 5,
        search_type: str = "hybrid",
        retrieval_mode: str = "chunks",
        tags: list[str] | None = None,
        jurisdiction: str | None = None,
        doc_type: str | None = None,
    ) -> KnowledgeAnswerResponse:
        """Get a generated answer from actuarial knowledge base.

        Args:
            query: Question to answer.
            limit: Number of sources to use for generation.
            search_type: Search method - "hybrid", "semantic", or "keyword".
            retrieval_mode: How to retrieve results - "summaries", "chunks",
                or "hierarchical".
            tags: Filter by tags, as for ``search_knowledge``.
            jurisdiction: Filter by jurisdiction, as for ``search_knowledge``.
            doc_type: Filter by document type, as for ``search_knowledge``.

        Returns:
            KnowledgeAnswerResponse with generated answer and sources.

        Raises:
            APIConnectionError: If the API is unavailable.

        """
        payload: dict[str, typing.Any] = {
            "query": query,
            "limit": limit,
            "search_type": search_type,
            "retrieval_mode": retrieval_mode,
            **knowledge_filters(
                tags=tags, jurisdiction=jurisdiction, doc_type=doc_type
            ),
        }

        data = self._post("/api/v1/knowledge/answer", payload)
        return KnowledgeAnswerResponse.model_validate(data)
