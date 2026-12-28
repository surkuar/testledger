"""Configuration: rates, thresholds and input sources, loaded from ``testledger.yml``.

Every number here is an *assumption the organisation owns*. Defaults are
conservative industry figures; the memo prints them so finance can challenge them.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator

DEFAULT_FIX_COMMIT_PATTERN = r"\b(fix|fixes|fixed|bug|hotfix|regression|defect|patch)\b"
DEFAULT_TEST_PATH_PATTERNS = [
    r"(^|/)(test|tests|spec|specs|features|e2e|__tests__)(/|$)|_test\.|Test\.|\.spec\.|\.feature$"
]
DEFAULT_NON_CODE_PATH_PATTERNS = [
    r"\.(md|rst|adoc)$",
    r"(^|/)docs?/",
    r"^\.github/",
    r"(^|/)(CHANGELOG|HISTORY|AUTHORS|LICENSE)(?:-[^./]+)?$",
]


def _check_regex(pattern: str) -> None:
    try:
        re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise ValueError(f"{pattern!r} is not a valid regular expression ({exc})") from exc


class Rates(BaseModel):
    engineer_hourly_usd: float = Field(default=75.0, description="Fully loaded engineer cost per hour")
    ci_minute_usd: float = Field(
        default=0.008, description="CI compute cost per minute (GitHub-hosted Linux default)"
    )
    triage_minutes_per_false_alarm: float = Field(
        default=18.0, description="Avg minutes an engineer spends on a flaky failure"
    )
    maintenance_minutes_per_line: float = Field(
        default=1.5, description="Avg engineer minutes per changed test line"
    )
    regression_value_usd: float = Field(
        default=2000.0, description="Avg cost of a defect reaching production"
    )
    risk_coverage_value_usd: float = Field(
        default=0.0, description="Optional baseline value per stable test per window"
    )


class Thresholds(BaseModel):
    quarantine_flake_rate: float = 0.30
    fix_flake_rate: float = 0.10
    slow_test_seconds: float = 60.0
    min_executions_for_verdict: int = 5
    asset_roi: float = 0.5
    retire_min_cost_usd: float = Field(
        default=25.0, description="Tests cheaper than this per window are never 'retire', only 'hold'"
    )
    demote_layer_cost_ratio: float = 3.0
    ai_min_mutation_score: float = 0.5
    ai_min_assertion_density: float = 0.8
    fix_window_days: float = Field(
        default=3.0,
        gt=0,
        description="A genuine failure earns regression credit only if a fix commit lands within this many days",
    )


def _layer_variants(*names: str) -> list[str]:
    """Include plural directories and lowercase Java packages such as integrationtests."""
    return [name + suffix for name in names for suffix in ("", "s", "test", "tests")]


class LayerRules(BaseModel):
    """Token and directory rules that map test ids or paths to pyramid layers."""

    unit: list[str] = Field(default_factory=lambda: ["unit", "/test/", "Test."])
    service: list[str] = Field(
        default_factory=lambda: _layer_variants("api", "service", "integration", "contract")
    )
    ui: list[str] = Field(
        default_factory=lambda: (
            _layer_variants("ui", "e2e") + ["webui", "selenium", "playwright", "cucumber", "features/"]
        )
    )


class Narrative(BaseModel):
    """Optional LLM-written memo paragraph. Used only with `analyze --narrative`."""

    provider: Literal["ollama", "openai-compatible", "openai"] = Field(
        default="ollama",
        description="'ollama' or 'openai-compatible' (any OpenAI-compatible endpoint, same client) or 'openai'",
    )
    model: str = Field(default="llama3.1", description="Model name, echoed on the memo")
    endpoint: str = Field(
        default="http://localhost:11434/v1",
        description="Base URL of the OpenAI-compatible endpoint (local provider)",
    )
    api_key_env: str = Field(
        default="OPENAI_API_KEY", description="Env var holding the API key; never stored in files"
    )
    max_writeoffs: int = Field(default=10, description="Top write-off rows included in the prompt")
    timeout_s: float = 60.0


class _CISource(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _check_http_url(value: str) -> str:
    """Require an http(s) URL; the token is sent to this base URL."""
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.netloc or any(char.isspace() for char in value):
        raise ValueError("must be an http:// or https:// URL")
    return value


def _check_no_query_chars(value: str) -> str:
    """Reject '?' and '#', which would turn the rest of the value into a query string or fragment."""
    if "?" in value or "#" in value:
        raise ValueError("must not contain '?' or '#'")
    return value


def _check_path_segments(value: str) -> str:
    """Reject empty and dot segments in an identifier used in a URL path."""
    if any(segment in {"", ".", ".."} for segment in value.split("/")):
        raise ValueError("must not contain empty or dot path segments")
    return value


class GitHubSource(_CISource):
    repo: str = Field(pattern=r"^[\w.-]+/[\w.-]+$")
    workflow: str | None = Field(default=None, pattern=r"^[\w.-]+$")
    token_env: str = Field(default="GITHUB_TOKEN", min_length=1)
    max_runs: int = Field(default=200, gt=0, le=10_000)
    artifact_name_contains: str = "test"

    @field_validator("repo", "workflow")
    @classmethod
    def _identifiers_have_no_dot_segments(cls, value: str | None) -> str | None:
        return None if value is None else _check_path_segments(value)


class GitLabSource(_CISource):
    project: str = Field(pattern=r"^([1-9][0-9]*|[\w.-]+(/[\w.-]+)+)$")
    url: str = Field(default="https://gitlab.com", min_length=1)
    token_env: str = Field(default="GITLAB_TOKEN", min_length=1)
    max_pipelines: int = Field(default=100, gt=0, le=10_000)

    @field_validator("url")
    @classmethod
    def _url_is_http(cls, value: str) -> str:
        return _check_http_url(value)

    @field_validator("project")
    @classmethod
    def _project_has_no_dot_segments(cls, value: str) -> str:
        return value if value.isdigit() else _check_path_segments(value)

    @field_validator("project", mode="before")
    @classmethod
    def _project_id(cls, value: object) -> object:
        # YAML reads unquoted numeric project IDs as integers.
        return str(value) if type(value) is int else value


class JenkinsSource(_CISource):
    url: str = Field(min_length=1)
    job: str = Field(min_length=1)
    user_env: str = "JENKINS_USER"
    token_env: str = Field(default="JENKINS_TOKEN", min_length=1)
    max_builds: int = Field(default=100, gt=0, le=10_000)

    @field_validator("url")
    @classmethod
    def _url_is_http(cls, value: str) -> str:
        return _check_http_url(value)

    @field_validator("job")
    @classmethod
    def _job_has_no_dot_segments(cls, value: str) -> str:
        return _check_path_segments(_check_no_query_chars(value))


class AzureDevOpsSource(_CISource):
    org_url: str = Field(min_length=1)
    project: str = Field(min_length=1)
    definition: PositiveInt | None = None
    token_env: str = Field(default="AZURE_DEVOPS_TOKEN", min_length=1)
    max_builds: int = Field(default=100, gt=0, le=10_000)

    @field_validator("org_url")
    @classmethod
    def _org_url_is_http(cls, value: str) -> str:
        return _check_http_url(value)

    @field_validator("project")
    @classmethod
    def _project_has_no_query_chars(cls, value: str) -> str:
        return _check_no_query_chars(value)


class Sources(BaseModel):
    junit_globs: list[str] = Field(
        default_factory=lambda: [
            "**/surefire-reports/*.xml",
            "**/junit*.xml",
            "**/TEST-*.xml",
            "**/TestResult.xml",
        ]
    )
    cucumber_globs: list[str] = Field(default_factory=lambda: ["**/cucumber*.json"])
    allure_globs: list[str] = Field(
        default_factory=lambda: ["**/allure-results"],
        description="Allure results folders; one folder is one run, retries inside it become reruns",
    )
    git_repo: str | None = Field(
        default=".", description="Path to the repo for churn analysis; null disables"
    )
    fix_commit_pattern: str = Field(
        default=DEFAULT_FIX_COMMIT_PATTERN,
        description="Regex (case-insensitive) a commit subject must match to count as a bug fix",
    )
    test_path_patterns: list[str] = Field(
        default_factory=lambda: list(DEFAULT_TEST_PATH_PATTERNS),
        description="Regexes (case-insensitive, '/' separators) identifying test files; a path matching "
        "any one is a test. Drives maintenance churn and which files fix commits ignore",
    )
    non_code_path_patterns: list[str] = Field(
        default_factory=lambda: list(DEFAULT_NON_CODE_PATH_PATTERNS),
        description="Regexes (case-insensitive, '/' separators) identifying non-code files (docs, "
        "workflows, changelogs); a fix commit touching only test or non-code files is ignored. "
        "Set to [] to disable",
    )
    codeowners: str | None = Field(
        default="auto",
        description="Path to a CODEOWNERS file (relative to git_repo), 'auto' to look in "
        ".github/, the repo root and docs/ (GitHub's order), or null to disable team grouping",
    )
    github: GitHubSource | None = None
    gitlab: GitLabSource | None = None
    jenkins: JenkinsSource | None = None
    azure_devops: AzureDevOpsSource | None = None

    @field_validator("fix_commit_pattern")
    @classmethod
    def _valid_regex(cls, v: str) -> str:
        _check_regex(v)
        return v

    @field_validator("test_path_patterns")
    @classmethod
    def _valid_regex_list(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("needs at least one pattern")
        for pattern in v:
            _check_regex(pattern)
        return v

    @field_validator("non_code_path_patterns")
    @classmethod
    def _valid_non_code_regex_list(cls, v: list[str]) -> list[str]:
        for pattern in v:
            _check_regex(pattern)
        return v


class Config(BaseModel):
    org_name: str = "Your Organisation"
    window_days: int = 90
    rates: Rates = Field(default_factory=Rates)
    thresholds: Thresholds = Field(default_factory=Thresholds)
    layers: LayerRules = Field(default_factory=LayerRules)
    sources: Sources = Field(default_factory=Sources)
    narrative: Narrative = Field(default_factory=Narrative)
    ai_generated_markers: list[str] = Field(
        default_factory=lambda: [
            "@ai-generated",
            "Generated-By:",
            "Co-Authored-By: Copilot",
            "Co-Authored-By: Claude",
        ],
        description="Strings in test source or commit messages that mark a test as AI-generated",
    )

    @classmethod
    def load(cls, path: str | Path | None) -> Config:
        if path is None:
            return cls()
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Config not found: {p}")
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        return cls.model_validate(data)

    def dump_example(self) -> str:
        return yaml.safe_dump(self.model_dump(mode="json"), sort_keys=False)
