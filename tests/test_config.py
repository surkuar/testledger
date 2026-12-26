from pathlib import Path

import pytest
import typer
import yaml
from pydantic import ValidationError

from testledger.cli import _load_config
from testledger.config import Config


@pytest.mark.parametrize(
    ("source", "required", "limit", "defaults"),
    [
        (
            "github",
            {"repo": "acme/shop"},
            "max_runs",
            {
                "workflow": None,
                "token_env": "GITHUB_TOKEN",
                "max_runs": 200,
                "artifact_name_contains": "test",
            },
        ),
        (
            "gitlab",
            {"project": "team/shop"},
            "max_pipelines",
            {"url": "https://gitlab.com", "token_env": "GITLAB_TOKEN", "max_pipelines": 100},
        ),
        (
            "jenkins",
            {"url": "https://ci.example.org", "job": "shop/main"},
            "max_builds",
            {"user_env": "JENKINS_USER", "token_env": "JENKINS_TOKEN", "max_builds": 100},
        ),
        (
            "azure_devops",
            {"org_url": "https://dev.azure.com/acme", "project": "shop"},
            "max_builds",
            {"definition": None, "token_env": "AZURE_DEVOPS_TOKEN", "max_builds": 100},
        ),
    ],
)
def test_ci_source_config(tmp_path: Path, source, required, limit, defaults):
    path = tmp_path / "testledger.yml"

    def load(settings):
        path.write_text(yaml.safe_dump({"sources": {source: settings}}), encoding="utf-8")
        return getattr(_load_config(path).sources, source)

    for key, value in [("token-env", "MY_TOKEN"), (limit, "lots"), (limit, 0)]:
        with pytest.raises(typer.BadParameter) as exc:
            load({**required, key: value})
        assert f"sources.{source}.{key}" in str(exc.value)

    for key in required:
        with pytest.raises(typer.BadParameter) as exc:
            load({k: v for k, v in required.items() if k != key})
        assert f"sources.{source}.{key}" in str(exc.value)

    assert load(required).model_dump() == {**required, **defaults}


@pytest.mark.parametrize("project", [123, "123", "team/subgroup/shop"])
def test_gitlab_project_id_or_path(project):
    cfg = Config.model_validate({"sources": {"gitlab": {"project": project}}})
    assert cfg.sources.gitlab.project == str(project)


@pytest.mark.parametrize(
    ("source", "settings", "field"),
    [
        ("github", {"repo": "shop"}, "repo"),
        ("gitlab", {"project": "team/"}, "project"),
        (
            "azure_devops",
            {"org_url": "https://dev.azure.com/acme", "project": "shop", "definition": 0},
            "definition",
        ),
    ],
)
def test_invalid_ci_identifier(source, settings, field):
    with pytest.raises(ValidationError, match=field):
        Config.model_validate({"sources": {source: settings}})


@pytest.mark.parametrize(
    "sources",
    [
        {"github": {"repo": "../..x"}},
        {"github": {"repo": "a/b?x=1"}},
        {"github": {"repo": "a/b", "workflow": "../../x"}},
        {"github": {"repo": "a/b", "workflow": "ci.yml?x=1"}},
        {"gitlab": {"project": "a/../b"}},
        {"gitlab": {"project": "a?x/b"}},
        {"jenkins": {"url": "https://ci.example.com", "job": "../../x"}},
        {"jenkins": {"url": "https://ci.example.com", "job": "folder//job"}},
        {"jenkins": {"url": "https://ci.example.com", "job": "shop?x=1"}},
        {"jenkins": {"url": "https://ci.example.com", "job": "shop#frag"}},
        {"azure_devops": {"org_url": "https://dev.azure.com/acme", "project": "Shop?x=1"}},
        {"azure_devops": {"org_url": "https://dev.azure.com/acme", "project": "Shop#frag"}},
    ],
)
def test_ci_source_identifiers_reject_path_traversal(sources):
    with pytest.raises(ValidationError):
        Config.model_validate({"sources": sources})


@pytest.mark.parametrize(
    "sources",
    [
        {"gitlab": {"url": "file:///etc/passwd", "project": "group/shop"}},
        {"jenkins": {"url": "ftp://ci.example.com", "job": "shop"}},
        {"azure_devops": {"org_url": "javascript:alert(1)", "project": "Shop"}},
        {"azure_devops": {"org_url": "https://", "project": "Shop"}},
    ],
)
def test_ci_source_urls_require_http_scheme(sources):
    with pytest.raises(ValidationError):
        Config.model_validate({"sources": sources})


@pytest.mark.parametrize(
    "sources",
    [
        {"github": {"repo": "a/b", "token_env": ""}},
        {"gitlab": {"project": "group/shop", "token_env": ""}},
        {"jenkins": {"url": "https://ci.example.com", "job": "shop", "token_env": ""}},
        {"azure_devops": {"org_url": "https://dev.azure.com/acme", "project": "Shop", "token_env": ""}},
        {"github": {"repo": "a/b", "max_runs": 10_001}},
        {"gitlab": {"project": "group/shop", "max_pipelines": 10**9}},
        {"jenkins": {"url": "https://ci.example.com", "job": "shop", "max_builds": 10**9}},
        {"azure_devops": {"org_url": "https://dev.azure.com/acme", "project": "Shop", "max_builds": 10**9}},
    ],
)
def test_ci_source_token_env_and_limits_are_bounded(sources):
    with pytest.raises(ValidationError):
        Config.model_validate({"sources": sources})


def test_ci_source_validation_keeps_legitimate_values():
    cfg = Config.model_validate(
        {
            "sources": {
                "github": {"repo": "acme/shop.web", "workflow": "ci.yml", "max_runs": 10_000},
                "gitlab": {"url": "https://gitlab.example.com", "project": "team/sub/shop"},
                "jenkins": {"url": "http://localhost:8080", "job": "folder/shop main"},
                "azure_devops": {
                    "org_url": "https://dev.azure.com/acme",
                    "project": "Shop Web",
                },
            }
        }
    )
    assert cfg.sources.gitlab.project == "team/sub/shop"
    assert cfg.sources.jenkins.job == "folder/shop main"
