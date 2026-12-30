"""Reproducible end-to-end V1 demo: ingest, ask, revise, maintain and repair."""
from __future__ import annotations
import json
import tempfile
from pathlib import Path
from answerpatch.engine import AnswerPatch


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="answerpatch-demo-") as directory:
        app = AnswerPatch(Path(directory) / "demo.db")
        app.add_source(
            "employee-handbook",
            "Employees may work remotely on Mondays and Fridays. "
            "Expense claims must be submitted within 30 days.",
        )
        answer = app.answer_question(
            "Which days may employees work remotely?", "employee-handbook"
        )
        print("INITIAL ANSWER")
        print(json.dumps(answer, indent=2))
        app.revise_source(
            "employee-handbook",
            "Employees may work remotely on Mondays, Wednesdays and Fridays. "
            "Expense claims must be submitted within 30 days.",
        )
        maintenance = app.maintain(answer["answer_id"])
        print("\nMAINTENANCE")
        print(json.dumps(maintenance, indent=2))
        repair = app.approve_repair(
            answer["answer_id"],
            0,
            "Employees may work remotely on Mondays, Wednesdays and Fridays.",
            "employee-handbook",
        )
        print("\nAPPROVED REPAIR")
        print(json.dumps(repair, indent=2))
        print("\nIMMUTABLE ANSWER HISTORY")
        print(json.dumps(app.answer_versions(answer["answer_id"]), indent=2))


if __name__ == "__main__":
    main()
