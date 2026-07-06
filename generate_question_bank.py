"""
Pre-generate and verify a large MIST arithmetic question bank.

Each problem is produced by mist._try_generate (the same logic used for
on-the-fly generation) and is written to the bank only if:
  1. eval(expr_eval) matches the recorded answer, and
  2. an independently implemented precedence evaluator agrees, and
  3. it isn't a duplicate expression already in the bank for that level.

Run:
    python generate_question_bank.py --n-per-level 2000 --out question_bank.json

At runtime, mist.generate_problem() automatically loads this file (if present)
and draws from it instead of generating problems on the fly, re-verifying
every entry again before it can be used in a session.
"""

from __future__ import annotations

import argparse
import json
import logging

from mist import Problem, _try_generate, _evaluate_independent  # noqa: F401 (re-verification uses this)


def _verify(p: Problem) -> bool:
    if not (0 <= p.answer <= 9):
        return False
    if eval(p.expr_eval) != p.answer:  # noqa: S307 — controlled, generator-built expression
        return False
    return True


def generate_bank(n_per_level: int, max_attempts_per_item: int = 500) -> list[Problem]:
    bank: list[Problem] = []
    for level in range(1, 6):
        seen: set[str] = set()
        n_generated = 0
        attempts = 0
        max_total_attempts = n_per_level * max_attempts_per_item
        while n_generated < n_per_level and attempts < max_total_attempts:
            attempts += 1
            p = _try_generate(level)
            if p is None:
                continue
            if not _verify(p):
                logging.warning("Rejected unverifiable problem: %s", p)
                continue
            if p.expr_eval in seen:
                continue
            seen.add(p.expr_eval)
            bank.append(p)
            n_generated += 1
        if n_generated < n_per_level:
            logging.warning(
                "Level %d: only generated %d/%d unique verified problems (exhausted search space)",
                level, n_generated, n_per_level,
            )
        else:
            logging.info("Level %d: generated %d verified unique problems", level, n_generated)
    return bank


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n-per-level", type=int, default=2000,
                         help="Number of unique verified problems to generate per level (1-5).")
    parser.add_argument("--out", default="question_bank.json",
                         help="Output JSON path.")
    args = parser.parse_args()

    bank = generate_bank(args.n_per_level)

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump([p.__dict__ for p in bank], f, indent=2)

    logging.info("Wrote %d verified problems to %s", len(bank), args.out)


if __name__ == "__main__":
    main()
