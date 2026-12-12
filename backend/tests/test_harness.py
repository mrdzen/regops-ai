"""Structure checks for the AI harness (AGENTS.md, .ai/skills, .claude/skills symlinks)."""

import json
import re
import subprocess
from pathlib import Path

import pytest

from app.config import ROOT

SKILLS = ROOT / ".ai" / "skills"
MOUNT = ROOT / ".claude" / "skills"
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
BUILTIN_NAMES = {"code-review", "simplify", "init", "review", "security-review"}

skill_dirs = sorted(p for p in SKILLS.iterdir() if p.is_dir())


def _frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, f"{path}: missing frontmatter"
    fields = {}
    for line in m.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


AGENTS_FILES = [
    "AGENTS.md",
    ".ai/specs/AGENTS.md",
    "backend/AGENTS.md",
    "backend/app/pipeline/AGENTS.md",
    "backend/app/agent/AGENTS.md",
    "frontend/AGENTS.md",
]


def test_every_agents_md_is_listed():
    """A new folder-level AGENTS.md joins `AGENTS_FILES`, so the checks below cover it."""
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--", "AGENTS.md", "**/AGENTS.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert sorted(out.split()) == sorted(AGENTS_FILES)


@pytest.mark.parametrize("path", AGENTS_FILES)
def test_agents_md_has_a_claude_md_include_beside_it(path):
    """Claude Code loads a folder's CLAUDE.md when work starts there; it must include the AGENTS.md and nothing else."""
    assert (ROOT / path).with_name("CLAUDE.md").read_text(encoding="utf-8").strip() == "@AGENTS.md"


@pytest.mark.parametrize("path", AGENTS_FILES[1:])
def test_folder_agents_md_is_in_the_task_router(path):
    router = (ROOT / "AGENTS.md").read_text(encoding="utf-8").split("## Task Router", 1)[1].split("\n## ", 1)[0]
    assert f"`{path}`" in router


@pytest.mark.parametrize("path", AGENTS_FILES)
def test_agents_md_boundary_sections_in_order(path):
    headings = re.findall(r"^## (.+)$", (ROOT / path).read_text(encoding="utf-8"), re.M)
    required = ["Always", "Ask First", "Never", "Validation Commands"]
    positions = [headings.index(h) for h in required]
    assert positions == sorted(positions), f"{path}: boundary sections out of order"


def test_task_router_paths_exist():
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    router = text.split("## Task Router", 1)[1].split("\n## ", 1)[0]
    paths = re.findall(r"`([^`\s]+\.(?:md|py))`", router)
    assert paths
    missing = [p for p in paths if "*" not in p and not (ROOT / p).exists()]
    assert not missing, f"Task Router points to missing files: {missing}"


@pytest.mark.parametrize("skill", skill_dirs, ids=lambda p: p.name)
def test_skill_frontmatter(skill):
    fm = _frontmatter(skill / "SKILL.md")
    assert set(fm) == {"name", "description"}
    assert fm["name"] == skill.name
    assert NAME_RE.match(fm["name"]) and len(fm["name"]) <= 64
    assert fm["name"] not in BUILTIN_NAMES
    assert 0 < len(fm["description"]) <= 1024


@pytest.mark.parametrize("skill", skill_dirs, ids=lambda p: p.name)
def test_skill_is_mounted_by_relative_symlink(skill):
    link = MOUNT / skill.name
    assert link.is_symlink(), f"missing .claude/skills/{skill.name}"
    assert not Path(link.readlink()).is_absolute()
    assert link.resolve() == skill.resolve()


def test_no_dangling_mounts():
    for link in MOUNT.iterdir():
        assert link.resolve().is_dir(), f"dangling mount {link}"


@pytest.mark.parametrize("skill", skill_dirs, ids=lambda p: p.name)
def test_skill_listed_in_readme(skill):
    assert f"`{skill.name}`" in (SKILLS / "README.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("skill", skill_dirs, ids=lambda p: p.name)
def test_skill_internal_references_exist(skill):
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    for ref in re.findall(r"`(references/[^`*]+\.md)`", text):
        assert (skill / ref).exists(), f"{skill.name}: missing {ref}"


SPECS = ROOT / ".ai" / "specs"
STATUS_RE = re.compile(r"^\**Status:\**\s*(Draft|Ready|In progress|Done)\b", re.M)
SPEC_NAME_RE = re.compile(r"^SPEC-\d{3}-[A-Z0-9]+(-[A-Z0-9]+)*\.md$")
SPIKE_NAME_RE = re.compile(r"^SPIKE-\d{3}-[A-Z0-9]+(-[A-Z0-9]+)*\.md$")


def test_specs_root_holds_only_product_and_rules():
    assert {p.name for p in SPECS.glob("*.md")} == {"AGENTS.md", "CLAUDE.md", "PRODUCT.md"}


@pytest.mark.parametrize("folder,pattern", [("implementation", SPEC_NAME_RE), ("spikes", SPIKE_NAME_RE)])
def test_spec_names_and_status(folder, pattern):
    for path in (SPECS / folder).glob("*.md"):
        if folder == "implementation" and path.name.startswith("SPIKE-"):
            pattern = SPIKE_NAME_RE
        assert pattern.match(path.name), f"bad spec name: {folder}/{path.name}"
        assert STATUS_RE.search(path.read_text(encoding="utf-8")), f"no valid status: {path.name}"


def test_implemented_specs_are_done_and_well_named():
    for path in (SPECS / "implemented").glob("*.md"):
        pattern = SPIKE_NAME_RE if path.name.startswith("SPIKE-") else SPEC_NAME_RE
        assert pattern.match(path.name), f"bad name: implemented/{path.name}"
        status = STATUS_RE.search(path.read_text(encoding="utf-8"))
        assert status and status.group(1) == "Done", f"implemented/{path.name} is not Done"


def test_spec_files_are_linked_by_current_path():
    for path in (SPECS / "implemented").glob("*.md"):
        prefix = "-".join(path.name.split("-")[:2])  # e.g. SPIKE-001
        for doc in ("AGENTS.md", "README.md", "spikes/001-sec-edgar/FINDINGS.md", ".ai/specs/PRODUCT.md"):
            text = (ROOT / doc).read_text(encoding="utf-8")
            for other in ("spikes", "implementation"):
                assert f".ai/specs/{other}/{prefix}" not in text, f"{doc} links a moved spec: {path.name}"


ADR_NAME_RE = re.compile(r"^ADR-\d{3}-[A-Z0-9]+(-[A-Z0-9]+)*\.md$")


def test_adr_names_and_links():
    adrs = list((ROOT / "docs" / "adr").glob("*.md"))
    assert adrs, "no ADRs found in docs/adr"
    docs = [ROOT / d for d in ("AGENTS.md", "README.md", "spikes/001-sec-edgar/FINDINGS.md", ".ai/specs/PRODUCT.md")]
    texts = "\n".join(d.read_text(encoding="utf-8") for d in docs)
    linked = set(re.findall(r"docs/adr/(ADR-\d{3}[^`)\s]*\.md)", texts))
    for path in adrs:
        assert ADR_NAME_RE.match(path.name), f"bad ADR name: {path.name}"
    missing = linked - {p.name for p in adrs}
    assert not missing, f"links to missing ADRs: {sorted(missing)}"


def test_spec_numbers_unique():
    numbers = [p.name.split("-")[1] for p in (SPECS / "implementation").glob("SPEC-*.md")]
    assert len(numbers) == len(set(numbers))


def _keys(obj: object) -> set[str]:
    if isinstance(obj, dict):
        return set(obj) | {k for v in obj.values() for k in _keys(v)}
    if isinstance(obj, list):
        return {k for v in obj for k in _keys(v)}
    return set()


GOLDEN_KEYS = {"expected", "golden", "status", "delta", "original_value", "revised_value"}
SPIKE_CASE_FILES = [ROOT / "cases.json", *sorted((ROOT / "spikes" / "001-sec-edgar").glob("eval*/cases_eval*.json"))]
BENCHMARK_CASE_FILES = sorted((ROOT / "benchmarks").glob("*/cases_*.json"))


def _cases(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("path", SPIKE_CASE_FILES + BENCHMARK_CASE_FILES, ids=lambda p: p.name)
def test_case_files_hold_public_inputs_only(path):
    cases = _cases(path)
    assert len({c["case_id"] for c in cases}) == len(cases)
    assert not _keys(cases) & GOLDEN_KEYS


@pytest.mark.parametrize("path", BENCHMARK_CASE_FILES, ids=lambda p: p.parent.name)
def test_benchmark_case_files_use_unseen_companies(path):
    ciks = [c["cik"].zfill(10) for c in _cases(path)]
    assert len(set(ciks)) == len(ciks)
    seen = {c["cik"].zfill(10) for f in SPIKE_CASE_FILES + BENCHMARK_CASE_FILES if f != path for c in _cases(f)}
    assert not set(ciks) & seen


def test_production_stack_publishes_only_the_web_server():
    """SPEC-007: PostgreSQL, Redis, the API and the worker are reachable only inside the Compose network."""
    text = (ROOT / "compose.prod.yml").read_text(encoding="utf-8").split("\nservices:\n", 1)[1]
    blocks = re.split(r"^  (\w+):\n", text.split("\nvolumes:\n", 1)[0], flags=re.M)[1:]
    services = dict(zip(blocks[::2], blocks[1::2], strict=True))
    assert {"web", "api", "worker", "migrate", "postgres", "redis"} <= set(services)
    assert [name for name, body in services.items() if "ports:" in body] == ["web"]


def test_workflows_never_run_untrusted_code_with_secrets():
    """SPEC-007: `pull_request_target` would give a fork's PR the deploy secrets."""
    for path in (ROOT / ".github" / "workflows").glob("*.yml"):
        assert "pull_request_target" not in path.read_text(encoding="utf-8"), path.name
