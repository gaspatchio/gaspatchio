# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Tier 1: Verify skill files exist and have valid structure.

These tests are deterministic, free, and run in milliseconds.
They catch: missing files, broken frontmatter, missing sections.
"""

import re
import tomllib
from pathlib import Path

import pytest
import yaml

SKILLS_DIR = Path(__file__).resolve().parent.parent.parent / "skills"

with (SKILLS_DIR / "skills.toml").open("rb") as _fh:
    EXPECTED_SKILLS = list(tomllib.load(_fh)["order"])


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_skill_exists(skill_name: str) -> None:
    """Every expected skill has a SKILL.md file."""
    skill_path = SKILLS_DIR / skill_name / "SKILL.md"
    assert skill_path.exists(), f"Missing: {skill_path}"


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_skill_has_valid_frontmatter(skill_name: str) -> None:
    """Every skill has YAML frontmatter with name and description."""
    content = (SKILLS_DIR / skill_name / "SKILL.md").read_text()
    assert content.startswith("---"), f"{skill_name} missing YAML frontmatter"

    parts = content.split("---", 2)
    assert len(parts) >= 3, f"{skill_name} frontmatter not properly closed"

    fm = yaml.safe_load(parts[1])
    assert "name" in fm, f"{skill_name} missing 'name' in frontmatter"
    assert "description" in fm, f"{skill_name} missing 'description' in frontmatter"
    assert fm["description"].startswith("Use when"), (
        f"{skill_name} description should start with 'Use when' for discoverability"
    )


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_skill_mentions_standalone(skill_name: str) -> None:
    """Every skill documents that it can be used independently."""
    content = (SKILLS_DIR / skill_name / "SKILL.md").read_text().lower()
    assert "standalone" in content or "independent" in content, (
        f"{skill_name} must mention standalone/independent invocation"
    )


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_skill_has_completion_gate(skill_name: str) -> None:
    """Every skill has a completion gate or hard gate."""
    content = (SKILLS_DIR / skill_name / "SKILL.md").read_text().lower()
    assert "gate" in content or "checklist" in content or "completion" in content, (
        f"{skill_name} must have a completion gate"
    )


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_skill_stays_under_the_line_guidance(skill_name: str) -> None:
    """SKILL.md loads whole when the skill fires, so detail belongs in references."""
    lines = (SKILLS_DIR / skill_name / "SKILL.md").read_text().count("\n")
    assert lines <= 500, f"{skill_name} SKILL.md is {lines} lines; move detail to references/"


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_skill_reference_links_resolve(skill_name: str) -> None:
    """A relative link in SKILL.md or a reference file names a file that exists."""
    skill_dir = SKILLS_DIR / skill_name
    for doc in [skill_dir / "SKILL.md", *sorted(skill_dir.glob("references/*.md"))]:
        for target in re.findall(r"\]\(([^)#\s]+\.md)\)", doc.read_text()):
            if "://" not in target:
                assert (doc.parent / target).is_file(), f"{doc.name}: broken link {target}"


def test_model_building_has_references() -> None:
    """Building skill has at least 6 reference files."""
    refs = list((SKILLS_DIR / "gaspatchio-model-building" / "references").iterdir())
    ref_names = [r.name for r in refs]
    assert len(refs) >= 6, f"Expected 6+ reference files, got {len(refs)}: {ref_names}"


def test_model_reconciliation_has_techniques() -> None:
    """Reconciliation skill has at least 8 technique reference files."""
    refs = list((SKILLS_DIR / "gaspatchio-model-reconciliation" / "references").iterdir())
    ref_names = [r.name for r in refs]
    assert len(refs) >= 8, f"Expected 8+ technique files, got {len(refs)}: {ref_names}"


def test_model_review_has_references() -> None:
    """Review skill has antipatterns and ASOP 56 reference files."""
    refs_dir = SKILLS_DIR / "gaspatchio-model-review" / "references"
    assert (refs_dir / "gaspatchio-antipatterns.md").exists(), "Missing gaspatchio-antipatterns.md"
    assert (refs_dir / "asop56-checklist.md").exists(), "Missing asop56-checklist.md"


def test_extending_has_references() -> None:
    """Extending skill has accessor template, performance ladder, and anti-patterns."""
    refs_dir = SKILLS_DIR / "gaspatchio-extending" / "references"
    assert (refs_dir / "accessor-template.md").exists(), "Missing accessor-template.md"
    assert (refs_dir / "performance-ladder.md").exists(), "Missing performance-ladder.md"
    assert (refs_dir / "anti-patterns.md").exists(), "Missing anti-patterns.md"


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_skill_has_integration_section(skill_name: str) -> None:
    """Every skill has an Integration section mapping the workflow DAG."""
    content = (SKILLS_DIR / skill_name / "SKILL.md").read_text()
    assert "## Integration" in content, (
        f"{skill_name} must have an '## Integration' section mapping "
        f"called-by, required-next, and routes-to relationships"
    )


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_skill_has_red_flags(skill_name: str) -> None:
    """Every skill has a Red Flags or anti-rationalization table."""
    content = (SKILLS_DIR / skill_name / "SKILL.md").read_text().lower()
    assert "red flag" in content or "anti-rational" in content or "distrust" in content, (
        f"{skill_name} must have a Red Flags, Anti-rationalization, "
        f"or Distrust-Based section to prevent skill skipping"
    )


# --- Skill routing DAG tests ---
# These verify the workflow connections between skills are documented.

def test_building_routes_to_reconciliation() -> None:
    """model-building must route to model-reconciliation as REQUIRED."""
    content = (SKILLS_DIR / "gaspatchio-model-building" / "SKILL.md").read_text()
    assert "model-reconciliation" in content
    assert "REQUIRED" in content


def test_building_routes_to_review() -> None:
    """model-building must route to model-review as a recommended, optional step.

    Audit and governance is one separate, optional skill: a build that skips
    it has not failed.
    """
    content = (SKILLS_DIR / "gaspatchio-model-building" / "SKILL.md").read_text()
    assert "model-review" in content
    assert "Recommended next step (optional)" in content


def test_building_routes_to_scenarios() -> None:
    """model-building must route to model-scenarios as REQUIRED."""
    content = (SKILLS_DIR / "gaspatchio-model-building" / "SKILL.md").read_text()
    assert "model-scenarios" in content


def test_discovery_routes_to_building() -> None:
    """model-discovery must route to model-building after spec approval."""
    content = (SKILLS_DIR / "gaspatchio-model-discovery" / "SKILL.md").read_text()
    assert "model-building" in content


def test_discovery_mentions_excel_porting() -> None:
    """model-discovery must explicitly mention Excel porting as a trigger."""
    content = (SKILLS_DIR / "gaspatchio-model-discovery" / "SKILL.md").read_text().lower()
    assert "excel" in content, "model-discovery must mention Excel porting"


def test_quickstart_routes_to_discovery() -> None:
    """quickstart must route to model-discovery for new models."""
    content = (SKILLS_DIR / "gaspatchio-quickstart" / "SKILL.md").read_text()
    assert "model-discovery" in content


def test_review_routes_to_extending() -> None:
    """model-review must route to extending when anti-patterns are found."""
    content = (SKILLS_DIR / "gaspatchio-model-review" / "SKILL.md").read_text()
    assert "extending" in content


def test_output_file_flag_consistency() -> None:
    """Skills referencing --output-file must use it with gspio commands."""
    for skill_name in EXPECTED_SKILLS:
        content = (SKILLS_DIR / skill_name / "SKILL.md").read_text()
        if "--output-file" in content:
            # If a skill references --output-file, it must be with a gspio command
            assert "gspio" in content, (
                f"{skill_name} references --output-file but not a gspio command"
            )


def test_expected_skills_cover_all_directories() -> None:
    """EXPECTED_SKILLS (from the registry) matches the skill directories on disk."""
    on_disk = {p.parent.name for p in SKILLS_DIR.glob("*/SKILL.md")}
    assert set(EXPECTED_SKILLS) == on_disk, (
        f"registry-only={set(EXPECTED_SKILLS) - on_disk} "
        f"disk-only={on_disk - set(EXPECTED_SKILLS)}"
    )


# --- Anthropic structural rubric (L1 safe subset) ---

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
REF_LINK_RE = re.compile(r"\]\(([^)]+)\)")


def _frontmatter(skill_name: str) -> dict:
    """Parse and return the YAML frontmatter of a skill's SKILL.md."""
    content = (SKILLS_DIR / skill_name / "SKILL.md").read_text()
    return yaml.safe_load(content.split("---", 2)[1])


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_frontmatter_name_matches_dir(skill_name: str) -> None:
    """Open Agent Skills spec: frontmatter name must equal the parent directory."""
    assert _frontmatter(skill_name)["name"] == skill_name


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_skill_md_under_600_lines(skill_name: str) -> None:
    """Anthropic guidance: keep SKILL.md under 600 lines (split into references)."""
    n = len((SKILLS_DIR / skill_name / "SKILL.md").read_text().splitlines())
    assert n <= 600, f"{skill_name} SKILL.md is {n} lines (max 600)"


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_skill_name_is_valid_kebab(skill_name: str) -> None:
    """The frontmatter name is lowercase kebab-case and <= 64 chars."""
    name = _frontmatter(skill_name)["name"]
    assert NAME_RE.match(name), f"{skill_name}: name '{name}' is not kebab-case"
    assert len(name) <= 64, f"{skill_name}: name exceeds 64 chars"


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_skill_description_within_1024(skill_name: str) -> None:
    """The frontmatter description is within Anthropic's 1024-char limit."""
    desc = _frontmatter(skill_name)["description"]
    assert len(desc) <= 1024, f"{skill_name}: description is {len(desc)} chars (max 1024)"


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_references_one_level_deep(skill_name: str) -> None:
    """A reference file must not link onward to another reference (one level deep)."""
    refs = SKILLS_DIR / skill_name / "references"
    if not refs.is_dir():
        return
    for md in refs.glob("*.md"):
        for target in REF_LINK_RE.findall(md.read_text()):
            assert "references/" not in target, (
                f"{md.relative_to(SKILLS_DIR)} links onward to a reference: {target}"
            )


def test_name_rule_rejects_bad_names() -> None:
    """The kebab-case rule rejects caps/underscores and namespace prefixes."""
    assert not NAME_RE.match("Gaspatchio_Quickstart")
    assert not NAME_RE.match("my/skill")
    assert NAME_RE.match("gaspatchio-quickstart")


# --- Read size: what an agent can take in one tool call ---------------------
#
# Codex CLI 0.166.0 cuts one tool output at 10,000 tokens (its model cache's
# truncation_policy), keeping the head and tail and dropping the middle. At its
# own reckoning of about four bytes a token that is about 40 KB, and code-heavy
# markdown tokenizes denser than that. An agent that read several
# SKILL.md files in one command lost the middle of them without knowing it
# (2026-11-10). So each SKILL.md has to fit one read with room
# to spare, and an index says which one to read and to read one per call.

SKILL_MD_MAX_BYTES = 24_000
INDEX_SKILL = "gaspatchio-skill-index"
INDEX_MAX_BYTES = 4_000


@pytest.mark.parametrize("skill_name", EXPECTED_SKILLS)
def test_skill_md_fits_one_read(skill_name: str) -> None:
    """A SKILL.md stays well under one tool call's output limit."""
    size = (SKILLS_DIR / skill_name / "SKILL.md").stat().st_size
    assert size <= SKILL_MD_MAX_BYTES, (
        f"{skill_name} SKILL.md is {size:,} bytes (max {SKILL_MD_MAX_BYTES:,}); "
        "move detail to references/ and link it"
    )


def test_index_routes_to_every_skill_one_read_at_a_time() -> None:
    """The index names every other skill and says to read one SKILL.md per call."""
    path = SKILLS_DIR / INDEX_SKILL / "SKILL.md"
    assert path.stat().st_size <= INDEX_MAX_BYTES
    text = path.read_text()
    for name in EXPECTED_SKILLS:
        if name != INDEX_SKILL:
            assert f"`{name}`" in text, f"the index does not route to {name}"
    assert "one SKILL.md per tool call" in " ".join(text.split())


def test_index_is_first_in_routing_order() -> None:
    """An agent that reads the registry in order meets the index first."""
    assert EXPECTED_SKILLS[0] == INDEX_SKILL


def test_docs_lookups_are_read_where_they_answer() -> None:
    """``gspio docs`` output is read in the terminal, never redirected to a file.

    Agents wrote ``gspio docs`` answers to a file, and their record could
    then not tell which docs version had answered. The index and
    the building skill's look-up gate both say so.
    """
    for name in (INDEX_SKILL, "gaspatchio-model-building"):
        text = " ".join((SKILLS_DIR / name / "SKILL.md").read_text().split())
        assert "do not redirect `gspio docs` output to a file" in text.lower(), name


def test_the_first_period_from_a_column_is_the_shifts_fill() -> None:
    """The gotcha list opens each run with its own value through the shift's fill.

    It once taught a ``when(af.month == 0)`` patch, written before a shift's
    fill could be a column; the fill takes one now, and the row says so.
    """
    text = (SKILLS_DIR / "gaspatchio-model-building" / "references" / "gotchas.md").read_text()
    assert "previous_period(fill_value=af.opening_value)" in text
    assert "a column is refused" not in text


def test_a_null_branch_is_named_as_engine_native() -> None:
    """The gotcha list says ``None`` in a ``when`` branch runs only on Polars."""
    text = (SKILLS_DIR / "gaspatchio-model-building" / "references" / "gotchas.md").read_text()
    assert ".otherwise(None)" in text
    assert "engine_native" in text.split(".otherwise(None)", 1)[1].split("\n", 1)[0]


def test_the_unroll_advice_in_the_skills_says_where_it_stops_working() -> None:
    """Both references that teach unrolling give its limit and point past it."""
    refs = {
        "recursive-patterns": SKILLS_DIR
        / "gaspatchio-model-building"
        / "references"
        / "recursive-patterns.md",
        "spreadsheet-conversion": SKILLS_DIR
        / "gaspatchio-model-discovery"
        / "references"
        / "spreadsheet-conversion.md",
    }
    for name, path in refs.items():
        text = " ".join(path.read_text().split())
        assert "a few dozen periods" in text, name
        assert "square of the period count" in text, name


def test_the_tolerance_advice_in_the_skills_stops_at_an_unstable_step() -> None:
    """At an unstable step the sheet's order comes first; a NO left after it stands.

    Two multi-state rooms followed "use accumulate and the tolerance" onto an
    explicit Euler step that is unstable at extreme ages, where the two orders
    were percent apart and no tolerance could pass. The skills once told the
    agent to call the late values rounding and stop chasing them; ruled
    2026-11-25 (5): the NO stands, and the agent reports it with its cause,
    never passes it or explains it away. Ruled 2026-11-27: before that, the
    agent reproduces the sheet's order of operations with the sweep, the one
    loop over periods the pre-write gate allows.
    """
    references = (
        SKILLS_DIR / "gaspatchio-model-building" / "references" / "recursive-patterns.md",
        SKILLS_DIR / "gaspatchio-model-discovery" / "references" / "spreadsheet-conversion.md",
    )
    for path in references:
        text = " ".join(path.read_text().split())
        assert "at most 1 in size" in text, path.name
    for path in (
        *references,
        SKILLS_DIR / "gaspatchio-model-reconciliation" / "SKILL.md",
    ):
        text = " ".join(path.read_text().split())
        assert "NO on those values stands" in text or "NO on them stands" in text, path.name
        assert "Report the NO with its cause" in text, path.name
        assert "explain it away" in text, path.name
        assert "rather than chase them" not in text, path.name
        assert "rounding, not a result" not in text, path.name
        assert "sheet's order" in text, path.name
    reconciliation = " ".join(
        (SKILLS_DIR / "gaspatchio-model-reconciliation" / "SKILL.md").read_text().split()
    )
    assert "Reproduce the sheet's order of operations before you call it a NO." in (
        reconciliation
    )
    gate = " ".join((SKILLS_DIR / "gaspatchio-model-building" / "SKILL.md").read_text().split())
    assert "Allowed: an unstable sheet step (references/recursive-patterns.md)" in gate


def test_reconciliation_leads_with_the_grade() -> None:
    """The reconciliation skill decides by ``gspio grade`` on a table the one writer wrote.

    Ruled 2026-11-25: the grade's 1% is the tolerance, its report is the
    record, and the agent's expected table is written with
    ``write_expected_table`` from the source's values. The loop comes first in
    the file, before any diagnostic. Ruled 2026-11-26: the last grade runs
    with ``--audit`` before the model is called done; a sign-off or governance
    review beyond its four checks stays optional (2026-11-16).
    """
    text = (SKILLS_DIR / "gaspatchio-model-reconciliation" / "SKILL.md").read_text()
    flat = " ".join(text.split())
    grade = "uv run gspio grade model.py data.parquet --expected expected.parquet"
    assert f"{grade} --json -o grade.json" in flat
    assert "write_expected_table" in flat
    assert "id_column=" in flat
    assert "`None` marks a period the source gives no value for" in flat
    assert "`--audit` is optional" not in flat
    assert "Grade with `--audit` before you call the model done." in flat
    assert "The last grade runs with `--audit`" in flat
    assert text.index("## The loop") < text.index("diagnosing-a-no.md")


def test_each_negative_control_is_graded_not_only_diffed() -> None:
    """A control is graded; audit diff reads its model side beside the grade.

    One room checked its mutants only for which columns moved against a
    prediction and graded none of them, reading the diff as the test. The
    conversion skill says the diff goes beside the grade, never instead of it,
    and the controls table carries each mutant's grade (ruled 2026-11-27).
    """
    text = " ".join(
        (SKILLS_DIR / "gaspatchio-workbook-conversion" / "SKILL.md").read_text().split()
    )
    assert "`gspio grade` the copy against the same expected table: expect NO" in text
    assert "Beside the grade, never instead of it, `gspio audit diff`" in text
    assert "mutation, its grade, cells that stop reconciling" in text
