"""X5 — the Pages deploy must retry a transient API collision, but stay fail-closed.

Observed failure mode (runs 50201454263, 50203208339, 50203556043 and 8 of the
last 40 `Deploy GitHub Pages` runs): the artifact uploads fine and then
`actions/deploy-pages` gets

    400 Deployment request failed ... due to in progress deployment.
       Please cancel <repo-commit-sha> first or wait for it to complete.

The blocking sha is a *repository commit*, i.e. GitHub's own legacy branch build
for this repo — not a run inside this workflow (those are already serialised by
`concurrency: group: pages`). So the collision is transient and external.

The contract pinned here:
  1. tests still gate the deploy (a red tree never publishes);
  2. the first deploy attempt may fail without killing the job;
  3. a single, *bounded* retry runs only when attempt 1 failed;
  4. the job still fails when both attempts fail — a retry must not become a
     way to swallow a real deploy failure;
  5. no credentials are involved.

Text assertions on purpose: the other workflow tests in this suite do the same,
so the suite needs no YAML parser dependency.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github" / "workflows" / "pages.yml"


def _text() -> str:
    assert WF.exists(), "pages.yml must exist"
    return WF.read_text(encoding="utf-8")


def test_tests_still_gate_the_deploy() -> None:
    text = _text()
    i_tests = text.index("python -m pytest tests/ python/tests -q")
    i_build = text.index("python -m pipeline.cli build")
    i_artifact = text.index("actions/upload-pages-artifact")
    i_deploy = text.index("actions/deploy-pages")
    assert i_tests < i_build < i_artifact < i_deploy, (
        "the deploy order must stay: tests -> build -> artifact -> deploy"
    )
    assert "path: _site" in text


def test_first_attempt_is_allowed_to_fail_without_killing_the_job() -> None:
    text = _text()
    # `continue-on-error` on the first attempt is what makes the retry reachable;
    # without it a 400 ends the job before the wait step runs.
    first = text.index("id: deployment\n")
    block = text[first : text.index("id: deployment_retry")]
    assert "continue-on-error: true" in block, (
        "the first deploy attempt must be continue-on-error so the retry can run"
    )


def test_retry_is_single_and_bounded() -> None:
    text = _text()
    assert text.count("uses: actions/deploy-pages") == 2, (
        "exactly two deploy attempts: one try plus one bounded retry"
    )
    assert "steps.deployment.outcome == 'failure'" in text, (
        "the retry must be gated on attempt 1 failing"
    )
    # Bounded: one fixed sleep in the whole file, and no loop construct that
    # could spin forever against a deployment that never clears.
    deploy_section = text[text.index("id: deployment") :]
    assert "sleep 90" in deploy_section
    assert deploy_section.count("sleep ") == 1
    for loop in ("while ", "until ", "for i in", "retry until"):
        assert loop not in deploy_section, f"the retry must not contain a {loop!r} loop"


def test_both_attempts_failing_still_fails_the_job() -> None:
    text = _text()
    gate = "steps.deployment.outcome == 'failure' && steps.deployment_retry.outcome == 'failure'"
    assert gate in text, "a final gate must fire only when both attempts failed"
    # ...and that gate must actually exit non-zero.
    tail = text[text.index(gate) :]
    assert "exit 1" in tail, "the both-failed gate must exit non-zero (fail closed)"


def test_environment_url_comes_from_a_step_output() -> None:
    text = _text()
    assert "url: ${{ steps.deployed.outputs.page_url }}" in text
    # The URL must reach the script through `env:`, never via `${{ }}`
    # interpolation directly inside the `run:` body (GitHub's own guidance).
    publish = text[text.index("id: deployed") :]
    body = publish.split("run:", 1)[1]
    assert "URL_ATTEMPT_1:" in publish and "URL_ATTEMPT_2:" in publish
    assert "${{" not in body, "no expression may be interpolated into the run body"


def test_deploy_carries_no_credentials() -> None:
    text = _text()
    lowered = text.lower()
    assert "secrets." not in text
    for needle in ("kalshi_private_key", "kalshi_access_key_id", "private_key", "api_key"):
        assert needle not in lowered, f"pages.yml must not reference {needle}"


def test_concurrency_still_serialises_this_workflows_own_runs() -> None:
    text = _text()
    assert "group: pages" in text
    # Cancelling an in-flight deploy mid-write would be a new failure mode; the
    # retry addresses the collision instead of dropping runs on the floor.
    assert "cancel-in-progress: false" in text
