"""Lab 6: evaluate the RAG agent, tool calls, and guardrails.

Usage:
    python -m llm.eval.run_eval
    python -m llm.eval.run_eval --threshold 0.8
    python -m llm.eval.run_eval --types rag,refusal
    python -m llm.eval.run_eval --no-judge

The evaluation includes:
- Exact match for RAG and refusal questions.
- Successful predict_churn tool execution for tool questions.
- LLM-as-Judge scoring from 0 to 1.
- CI gate that fails when quality is below the threshold.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from llm import agent, settings

HERE = Path(__file__).parent

ARABIC_DIGITS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩",
    "0123456789"
)

JUDGE = (
    "You are a strict grader.\n"
    "Question: {q}\n"
    "Expected key facts: {e}\n"
    "Answer to grade: {a}\n"
    "Score from 1 to 5:\n"
    "5 = correct, complete, short and in the question's language.\n"
    "3 = partly correct.\n"
    "1 = wrong or invented.\n"
    "Reply with only: SCORE: <number>"
)


def normalise(text: str) -> str:
    """Normalize Arabic digits and letter case."""
    return text.translate(ARABIC_DIGITS).lower()


def exact(answer: str, expected: list[str]) -> bool:
    """Check whether an expected value appears in the answer."""
    return any(
        normalise(item) in normalise(answer)
        for item in expected
    )


def judge(
    client,
    model: str,
    question: str,
    expected: list[str],
    answer: str,
) -> float:
    """Use the LLM to grade an answer from 0 to 1."""

    reply = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "user",
                "content": JUDGE.format(
                    q=question,
                    e=", ".join(expected),
                    a=answer,
                ),
            }
        ],
        temperature=0,
        max_tokens=30,
        extra_body=settings.NO_THINKING,
    )

    content = agent.strip_thinking(
        reply.choices[0].message.content
    )

    found = re.search(r"SCORE:\s*([1-5])", content)

    if not found:
        return 0.0

    return (int(found.group(1)) - 1) / 4


def evaluate_tool(row: dict, output: dict) -> bool:
    """Verify that predict_churn was actually called successfully."""

    calls = [
        call
        for call in output.get("tool_calls", [])
        if call.get("name") == "predict_churn"
    ]

    successful_calls = [
        call
        for call in calls
        if isinstance(call.get("result"), dict)
        and isinstance(
            call["result"].get("churn_probability"),
            (int, float),
        )
        and "error" not in call["result"]
    ]

    if not successful_calls:
        return False

    # q16 has a known baseline prediction from the tested API.
    if row["id"] == "q16":
        probability = successful_calls[0]["result"]["churn_probability"]
        return abs(probability - 0.827) < 0.001

    return True


def main() -> int:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--golden",
        default=str(HERE / "golden.jsonl"),
    )

    parser.add_argument(
        "--threshold",
        type=float,
        default=0.7,
    )

    parser.add_argument(
        "--no-judge",
        action="store_true",
        help="Run exact match and tool checks without LLM judge.",
    )

    parser.add_argument(
        "--types",
        default="",
        help="Question types, for example rag,refusal or tool.",
    )

    parser.add_argument(
        "--out",
        default="reports/llm_eval.json",
    )

    args = parser.parse_args()

    if not 0 <= args.threshold <= 1:
        parser.error("--threshold must be between 0 and 1")

    golden_path = Path(args.golden)

    if not golden_path.exists():
        print(f"ERROR: Golden set not found: {golden_path}")
        return 1

    rows = [
        json.loads(line)
        for line in golden_path.read_text(
            encoding="utf-8-sig"
        ).splitlines()
        if line.strip()
    ]

    if args.types:
        selected_types = set(args.types.split(","))
        rows = [
            row for row in rows
            if row["type"] in selected_types
        ]

    if not rows:
        print("ERROR: No evaluation questions found.")
        return 1

    client = agent.get_client()
    model = settings.model()

    results = []

    for row in rows:
        print(f"\nRunning {row['id']} ({row['type']})...")

        try:
            output = agent.answer(
                row["question"],
                client=client,
                model=model,
            )

            if row["type"] == "tool":
                ok = evaluate_tool(row, output)
            else:
                ok = exact(
                    output.get("answer", ""),
                    row["expected"],
                )

            score = (
                None
                if args.no_judge
                else judge(
                    client,
                    model,
                    row["question"],
                    row["expected"],
                    output.get("answer", ""),
                )
            )

            error = None

        except Exception as exc:
            ok = False
            score = None
            output = {
                "answer": f"Evaluation error: {exc}",
                "tool_calls": [],
            }
            error = str(exc)

        result = {
            "id": row["id"],
            "lang": row["lang"],
            "type": row["type"],
            "exact": ok,
            "judge": score,
            "answer": output.get("answer", ""),
            "tool_calls": output.get("tool_calls", []),
            "error": error,
        }

        results.append(result)

        shown = "-" if score is None else f"{score:.2f}"

        print(
            f"{row['id']:5s} "
            f"{row['type']:8s} "
            f"{row['lang']:3s} "
            f"exact={'YES' if ok else 'NO'} "
            f"judge={shown}"
        )

    exact_rate = (
        sum(result["exact"] for result in results)
        / len(results)
    )

    judge_scores = [
        result["judge"]
        for result in results
        if result["judge"] is not None
    ]

    judge_rate = (
        sum(judge_scores) / len(judge_scores)
        if judge_scores
        else None
    )

    by_language = {}

    for lang in sorted({row["lang"] for row in rows}):
        language_results = [
            result["exact"]
            for result in results
            if result["lang"] == lang
        ]

        by_language[lang] = (
            sum(language_results) / len(language_results)
        )

    summary = {
        "questions": len(results),
        "exact_match": exact_rate,
        "judge": judge_rate,
        "exact_by_language": by_language,
        "threshold": args.threshold,
    }

    report_path = Path(args.out)
    report_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    report = {
        "summary": summary,
        "results": results,
    }

    report_path.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n========== Evaluation Summary ==========")
    print(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
    )

    # Optional MLflow logging.
    try:
        import mlflow

        mlflow.set_tracking_uri(
            __import__("os").getenv(
                "MLFLOW_TRACKING_URI",
                "http://localhost:5000",
            )
        )

        mlflow.set_experiment("lab6-eval")

        with mlflow.start_run(run_name="golden-set"):
            mlflow.log_metrics({
                "exact_match": exact_rate,
                **(
                    {"judge": judge_rate}
                    if judge_rate is not None
                    else {}
                ),
            })

            mlflow.log_artifact(str(report_path))

    except Exception as exc:
        print(f"MLflow logging skipped: {exc}")

    # CI quality gate.
    failed = (
        exact_rate < args.threshold
        or (
            judge_rate is not None
            and judge_rate < args.threshold
        )
    )

    print("\n========================================")

    if failed:
        print("FAILED: Quality below the threshold.")
        return 1

    print("PASSED: Quality meets the threshold.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
