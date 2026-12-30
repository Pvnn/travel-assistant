"""Sends each case in queries.yaml to the real agent and prints pass or fail.

    uv run python -m evals.run_evals                  # all cases
    uv run python -m evals.run_evals missing_dates    # only the ones named

Needs the database running. It calls the real model, so it costs money. With
NETRA_API_KEY set, the run also appears in Netra under Evaluation, Test Runs.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import sys
import uuid

from agno.run.base import RunStatus
from netra import Netra
from netra.evaluation import (
    BaseEvaluator,
    DatasetItem,
    EvaluatorConfig,
    EvaluatorContext,
    EvaluatorOutput,
    ScoreType,
)
from netra.evaluation.models import Dataset
import yaml

from app.agents.travel_agent import travel_agent
from app.config import settings
from app.tracing import start_tracing
from evals.checks import check, fill_dates

QUERIES = Path(__file__).parent / "queries.yaml"
PARALLEL = 5  # the Netra runner never uses fewer


def load_cases(names: list[str]) -> dict[str, dict]:
    cases = fill_dates(yaml.safe_load(QUERIES.read_text()), date.today())
    by_id = {case["id"]: case for case in cases}
    if unknown := [name for name in names if name not in by_id]:
        sys.exit(f"No such case: {', '.join(unknown)}")
    return {name: by_id[name] for name in names} if names else by_id


def chat(turns: list[str]) -> tuple[list[str], list[str], dict]:
    """One new chat: its replies, the tools it used and what it saved."""
    session_id = f"eval-{uuid.uuid4()}"  # new each time, so no case sees another
    replies, tools = [], []
    try:
        for message in turns:
            response = travel_agent.run(message, session_id=session_id)
            if response.status == RunStatus.error:
                raise RuntimeError(response.content)
            replies.append(str(response.content or ""))
            tools += [tool.tool_name for tool in response.tools or []]
        state = travel_agent.get_session_state(session_id=session_id)
    finally:
        travel_agent.delete_session(session_id)  # keep test chats out of the app
    return replies, tools, state


def run_case(case: dict) -> tuple[list[str], str]:
    """The failures and the last reply. A crash is a failure, not the end."""
    try:
        replies, tools, state = chat(case["turns"])
    except Exception as error:
        return [f"crashed: {error}"], ""
    return check(case["expect"], replies, tools, state), replies[-1]


class Expectations(BaseEvaluator):
    """Tells Netra the verdict that run_case already reached."""

    def __init__(self, failures: dict[str, list[str]]):
        super().__init__(
            EvaluatorConfig(
                name="expectations",
                label="Expectations",
                score_type=ScoreType.NUMERICAL,
            )
        )
        self.failures = failures

    def evaluate(self, context: EvaluatorContext) -> EvaluatorOutput:
        failures = self.failures[context.input["id"]]
        return EvaluatorOutput(
            evaluator_name=self.config.name,
            result=int(not failures),
            is_passed=not failures,
            reason="; ".join(failures) or "all checks passed",
        )


def run_in_netra(cases: dict[str, dict]) -> dict[str, tuple[list[str], str]]:
    results = {}
    failures = {}

    def task(item: dict) -> str:
        found, reply = run_case(cases[item["id"]])
        results[item["id"]] = (found, reply)
        failures[item["id"]] = found
        return reply

    settings.netra_env = "eval"  # keeps these traces apart from real chats
    start_tracing()
    Netra.evaluation.run_test_suite(
        name="travel-assistant",
        data=Dataset(
            items=[
                DatasetItem(
                    input={"id": name, "turns": case["turns"]},
                    expected_output=case["expect"],  # shown beside the reply
                )
                for name, case in cases.items()
            ]
        ),
        task=task,
        evaluators=[Expectations(failures)],
        max_concurrency=PARALLEL,
    )
    Netra.shutdown()  # send what is left before we exit
    return results


def run_locally(cases: dict[str, dict]) -> dict[str, tuple[list[str], str]]:
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        return dict(zip(cases, pool.map(run_case, cases.values())))


def main() -> None:
    cases = load_cases(sys.argv[1:])
    run = run_in_netra if settings.netra_api_key else run_locally
    results = run(cases)

    passed = 0
    print()
    for name in cases:
        failures, reply = results.get(name, (["did not run"], ""))
        passed += not failures
        print(f"{'FAIL' if failures else 'PASS'}  {name}")
        for failure in failures:
            print(f"        {failure}")
        if failures and reply:
            print(f"        reply: {' '.join(reply.split())[:300]}")
    print(f"\n{passed} of {len(cases)} passed, model {settings.llm_model}")
    sys.exit(passed != len(cases))


if __name__ == "__main__":
    main()
