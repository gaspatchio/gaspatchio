# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

# ABOUTME: Tests for gspio docs command.
# ABOUTME: Tests CLI argument parsing, JSON output, and error handling.
"""Tests for gspio docs command."""

import json
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from gaspatchio.api.client import APIConnectionError
from gaspatchio.api.models import (
    DocResult,
    DocsAnswerResponse,
    DocsSearchResponse,
)
from gaspatchio.cli import app

runner = CliRunner()


class TestDocsCommand:
    """Tests for the docs command."""

    def test_docs_help_shows_usage_guidance(self):
        """Docs --help shows LLM-friendly guidance."""
        result = runner.invoke(app, ["docs", "--help"])
        assert result.exit_code == 0
        assert "Search Gaspatchio framework documentation" in result.output
        # The help text mentions filtering and multiple searches
        assert "filters" in result.output
        assert "multiple searches" in result.output

    def test_docs_help_shows_filter_options(self):
        """Docs --help shows filter options for LLM discoverability."""
        result = runner.invoke(app, ["docs", "--help"])
        assert result.exit_code == 0
        # Check for short options (more robust against terminal width variations)
        # or the default values which indicate the options exist
        assert "-s" in result.output or "hybrid" in result.output  # search-type
        assert "-t" in result.output or "content-type" in result.output
        assert "code_example" in result.output
        assert "hybrid" in result.output

    def test_docs_help_shows_examples(self):
        """Docs --help shows example queries."""
        result = runner.invoke(app, ["docs", "--help"])
        assert result.exit_code == 0
        assert "gspio docs" in result.output

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_docs_returns_json(self, mock_client_class):
        """Docs command prints one JSON document under --json."""
        mock_client = MagicMock()
        mock_client.search_docs.return_value = DocsSearchResponse(
            results=[
                DocResult(
                    text="cumulative_survival() calculates...",
                    source_file="projection.py",
                    content_type="code_example",
                    score=0.92,
                    object_path=None,
                    has_code=True,
                )
            ],
            query="cumulative survival",
            count=1,
            search_type="hybrid",
            took_ms=42.0,
        )
        mock_client_class.return_value = mock_client

        result = runner.invoke(app, ["docs", "--json", "cumulative survival"])

        assert result.exit_code == 0
        output = json.loads(result.output)
        assert "results" in output
        assert output["query"] == "cumulative survival"

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_docs_with_limit_option(self, mock_client_class):
        """Docs -n flag sets result limit."""
        mock_client = MagicMock()
        mock_client.search_docs.return_value = DocsSearchResponse(
            results=[],
            query="test",
            count=0,
            search_type="hybrid",
            took_ms=10.0,
        )
        mock_client_class.return_value = mock_client

        result = runner.invoke(app, ["docs", "--json", "test", "-n", "15"])

        assert result.exit_code == 0
        mock_client.search_docs.assert_called_once_with(
            "test",
            limit=15,
            search_type="hybrid",
            content_type=None,
        )

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_docs_with_search_type_option(self, mock_client_class):
        """Docs -s flag sets search type."""
        mock_client = MagicMock()
        mock_client.search_docs.return_value = DocsSearchResponse(
            results=[],
            query="test",
            count=0,
            search_type="keyword",
            took_ms=10.0,
        )
        mock_client_class.return_value = mock_client

        result = runner.invoke(
            app, ["docs", "--json", "previous_period", "-s", "keyword"]
        )

        assert result.exit_code == 0
        mock_client.search_docs.assert_called_once_with(
            "previous_period",
            limit=10,
            search_type="keyword",
            content_type=None,
        )

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_docs_with_content_type_filter(self, mock_client_class):
        """Docs -t flag filters by content type."""
        mock_client = MagicMock()
        mock_client.search_docs.return_value = DocsSearchResponse(
            results=[],
            query="test",
            count=0,
            search_type="hybrid",
            took_ms=10.0,
        )
        mock_client_class.return_value = mock_client

        result = runner.invoke(
            app, ["docs", "--json", "cumulative survival", "-t", "code_example"]
        )

        assert result.exit_code == 0
        mock_client.search_docs.assert_called_once_with(
            "cumulative survival",
            limit=10,
            search_type="hybrid",
            content_type=["code_example"],
        )

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_docs_with_answer_flag(self, mock_client_class):
        """Docs --answer returns generated answer."""
        mock_client = MagicMock()
        mock_client.answer_docs.return_value = DocsAnswerResponse(
            answer="To calculate cumulative survival, use...",
            sources=[
                DocResult(
                    text="source text",
                    source_file="projection.py",
                    content_type="code",
                    score=0.9,
                    object_path=None,
                    has_code=True,
                )
            ],
            query="how to calculate survival",
            model="claude-3-sonnet",
            tokens_used=100,
            took_ms=1000.0,
        )
        mock_client_class.return_value = mock_client

        result = runner.invoke(
            app, ["docs", "--json", "how to calculate survival", "--answer"]
        )

        assert result.exit_code == 0
        output = json.loads(result.output)
        assert "answer" in output
        mock_client.answer_docs.assert_called_once_with(
            "how to calculate survival",
            limit=10,
            search_type="hybrid",
            content_type=None,
        )

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_docs_api_error_exits_nonzero(self, mock_client_class):
        """Docs exits with error code on API failure."""
        from gaspatchio.api.client import APIConnectionError

        mock_client = MagicMock()
        mock_client.search_docs.side_effect = APIConnectionError("API unavailable")
        mock_client_class.return_value = mock_client

        result = runner.invoke(app, ["docs", "--json", "test"])

        assert result.exit_code == 2
        assert "API unavailable" in result.output


class TestDocsPayloadTrimming:
    """#130: per-result truncation with a snippet window by default."""

    @staticmethod
    def _hit(text: str) -> DocResult:
        return DocResult(
            text=text,
            score=0.9,
            content_type="overview",
            source_file="rollforward.md",
            object_path=None,
            has_code=False,
        )

    def _mock_response(self, hits: list[DocResult]) -> DocsSearchResponse:
        return DocsSearchResponse(
            results=hits,
            query="rollforward state recursion",
            count=len(hits),
            search_type="hybrid",
            took_ms=10.0,
        )

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_whole_document_hit_truncates_to_window(self, mock_client_class):
        """The observed #130 case: a 9.3 KB page inlined whole."""
        page = (
            "Framework background prose. " * 150
            + "The rollforward walks the state recursion period by period. "
            + "More background prose. " * 150
        )
        mock_client = MagicMock()
        mock_client.search_docs.return_value = self._mock_response([self._hit(page)])
        mock_client_class.return_value = mock_client

        result = runner.invoke(app, ["docs", "--json", "rollforward state recursion"])

        assert result.exit_code == 0
        output = json.loads(result.output)
        hit = output["results"][0]
        assert hit["truncated"] is True
        assert hit["full_chars"] == len(page)
        # The window contains the matching sentence, not just the head.
        assert "rollforward walks the state recursion" in hit["text"]
        assert "--full" in hit["text"]

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_max_chars_zero_disables_truncation(self, mock_client_class):
        """--max-chars 0 means unlimited."""
        page = "Framework background prose. " * 300
        mock_client = MagicMock()
        mock_client.search_docs.return_value = self._mock_response([self._hit(page)])
        mock_client_class.return_value = mock_client

        result = runner.invoke(
            app, ["docs", "--json", "rollforward", "--max-chars", "0"]
        )

        assert result.exit_code == 0
        output = json.loads(result.output)
        assert output["results"][0]["text"] == page
        assert output["results"][0]["truncated"] is False

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_short_results_pass_through_unchanged(self, mock_client_class):
        """Results within budget are byte-identical to the server payload."""
        mock_client = MagicMock()
        mock_client.search_docs.return_value = self._mock_response(
            [self._hit("previous_period() shifts a list column back one period.")]
        )
        mock_client_class.return_value = mock_client

        result = runner.invoke(app, ["docs", "--json", "previous_period"])

        assert result.exit_code == 0
        output = json.loads(result.output)
        hit = output["results"][0]
        assert hit["truncated"] is False
        assert "--full" not in hit["text"]


class TestDocsAnswerFallback:
    """#119: a dead answer backend must not read as a dead retrieval surface."""

    @staticmethod
    def _hit(text: str) -> DocResult:
        """Build a minimal doc hit."""
        return DocResult(
            text=text,
            score=0.9,
            content_type="overview",
            source_file="frame.md",
            object_path=None,
            has_code=False,
        )

    def _search_response(self) -> DocsSearchResponse:
        """Build the search response the fallback should surface."""
        return DocsSearchResponse(
            results=[self._hit("An ActuarialFrame wraps a Polars DataFrame.")],
            query="ActuarialFrame",
            count=1,
            search_type="hybrid",
            took_ms=10.0,
        )

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_answer_server_error_falls_back_to_search(self, mock_client_class):
        """A 5xx from /answer degrades to search results, not a dead end.

        The vm20 room hit three weeks of 500s and the error text gave no
        hint that search still worked. The CLI now says so and shows the
        search results for the same query.
        """
        mock_client = MagicMock()
        mock_client.answer_docs.side_effect = APIConnectionError(
            'API error: 500 - {"detail":"Internal server error."}',
            status_code=500,
        )
        mock_client.search_docs.return_value = self._search_response()
        mock_client_class.return_value = mock_client

        result = runner.invoke(app, ["docs", "--json", "ActuarialFrame", "--answer"])

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert output["results"], "fallback must carry the search results"
        note = output.get("note") or ""
        assert "--answer" in note, "note must name the flag to retry"
        assert "search results" in note
        assert "Search still works" in result.stderr
        mock_client.search_docs.assert_called_once()

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_answer_503_also_falls_back(self, mock_client_class):
        """The server's own declared degradation (503) takes the same path."""
        mock_client = MagicMock()
        mock_client.answer_docs.side_effect = APIConnectionError(
            "API error: 503 - answer generation unavailable",
            status_code=503,
        )
        mock_client.search_docs.return_value = self._search_response()
        mock_client_class.return_value = mock_client

        result = runner.invoke(app, ["docs", "--json", "ActuarialFrame", "--answer"])

        assert result.exit_code == 0
        assert json.loads(result.stdout)["results"]

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_connection_error_still_fails_loudly(self, mock_client_class):
        """No status code means the whole API is unreachable — no fallback."""
        mock_client = MagicMock()
        mock_client.answer_docs.side_effect = APIConnectionError(
            "API unavailable: Could not connect."
        )
        mock_client_class.return_value = mock_client

        result = runner.invoke(app, ["docs", "--json", "ActuarialFrame", "--answer"])

        assert result.exit_code == 2
        mock_client.search_docs.assert_not_called()

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_no_search_promise_when_fallback_search_also_fails(self, mock_client_class):
        """The notice must not announce search results that never arrive.

        When /answer 5xxs and the fallback search then fails too, a notice
        printed before the search would promise results the command cannot
        deliver — contradicting the error that follows it.
        """
        mock_client = MagicMock()
        mock_client.answer_docs.side_effect = APIConnectionError(
            'API error: 500 - {"detail":"Internal server error."}',
            status_code=500,
        )
        mock_client.search_docs.side_effect = APIConnectionError(
            "API error: 500 - search is down too",
            status_code=500,
        )
        mock_client_class.return_value = mock_client

        result = runner.invoke(app, ["docs", "--json", "ActuarialFrame", "--answer"])

        assert result.exit_code == 2
        assert "Search still works" not in result.stderr


class TestDocsVersion:
    """gspio docs searches the docs of the installed gaspatchio, or of --docs-version."""

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_docs_version_is_passed_to_search_and_answer(self, mock_client_class):
        mock_client = MagicMock()
        mock_client.search_docs.return_value = DocsSearchResponse(
            results=[], query="q", count=0, search_type="hybrid", took_ms=1.0
        )
        mock_client.answer_docs.return_value = DocsAnswerResponse(
            answer="a", sources=[], query="q", model="m", tokens_used=1, took_ms=1.0
        )
        mock_client_class.return_value = mock_client

        runner.invoke(app, ["docs", "--json", "q", "--docs-version", "0.9.0"])
        runner.invoke(
            app, ["docs", "--json", "q", "--answer", "--docs-version", "0.9.0"]
        )

        assert mock_client.search_docs.call_args.kwargs["version"] == "0.9.0"
        assert mock_client.answer_docs.call_args.kwargs["version"] == "0.9.0"

    @patch("gaspatchio.cli.KnowledgeAPIClient")
    def test_version_served_is_in_the_json_and_a_substitute_is_said(
        self, mock_client_class
    ):
        note = "No docs index is published for gaspatchio 1.0.1; serving 1.0.0."
        mock_client = MagicMock()
        mock_client.search_docs.return_value = DocsSearchResponse(
            results=[],
            query="q",
            count=0,
            search_type="hybrid",
            took_ms=1.0,
            version="1.0.0",
            version_note=note,
        )
        mock_client_class.return_value = mock_client

        result = runner.invoke(app, ["docs", "--json", "q"])

        assert result.exit_code == 0
        output = json.loads(result.stdout)
        assert output["version"] == "1.0.0"
        assert output["version_note"] == note
        assert "serving 1.0.0" in result.stderr
