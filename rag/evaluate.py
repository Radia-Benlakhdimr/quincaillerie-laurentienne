"""Évaluation de l'agent « Conseiller Laurentien » (section 7.2 du cahier).

    cd api && python ../rag/evaluate.py                 # 40 questions (L3)
    cd api && python ../rag/evaluate.py --limit 20      # 20 premières (L2)

Produit :
- eval/results-<date>.json   : détail par question (réponse, sources, latence)
- eval/grading-<date>.csv    : grille à remplir par l'équipe (correcte / partielle /
  incorrecte) avec une colonne pour le SECOND évaluateur (25 % des questions,
  marquées « second_grader=oui »).
- un résumé des métriques automatiques à l'écran.

Métriques automatiques :
- succès de récupération @k : source attendue parmi les k premiers fragments ;
- exactitude des citations : les sources citées contiennent une source attendue ;
- exactitude des refus : refus attendu == refus obtenu ;
- indice de contenu : la réponse contient au moins un mot-clé attendu
  (indicateur seulement — l'exactitude officielle est la grille humaine) ;
- latence médiane et 95e centile.
"""

import argparse
import csv
import json
import statistics
import sys
import time
import unicodedata
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "api"))

from app.core.config import get_settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.services import rag  # noqa: E402


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    k = max(0, min(len(values) - 1, round(p / 100 * (len(values) - 1))))
    return values[k]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--k", type=int, default=get_settings().rag_top_k)
    args = ap.parse_args()
    questions = [json.loads(line) for line in (ROOT / "eval" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.limit:
        questions = questions[: args.limit]

    db = SessionLocal()
    rows = []
    try:
        for i, q in enumerate(questions):
            t0 = time.perf_counter()
            hits, _ = rag.retrieve(db, q["question"], k=args.k)
            ans = rag.answer(db, q["question"], q["language"])
            latency = (time.perf_counter() - t0) * 1000
            retrieved = [h.slug for h in hits]
            cited = [s["slug"] for s in ans.sources]
            exp = set(q["expected_sources"])
            rows.append({
                **q,
                "answer": ans.text,
                "refused": ans.refused,
                "refusal_reason": ans.reason,
                "retrieved": retrieved,
                "cited": cited,
                "retrieval_hit": (bool(exp & set(retrieved)) if exp else None),
                "citation_ok": (bool(exp & set(cited)) if exp and not q["expect_refusal"] else None),
                "refusal_ok": ans.refused == q["expect_refusal"],
                "content_hint": (any(norm(m) in norm(ans.text) for m in q["must_contain_any"]) if q["must_contain_any"] else None),
                "latency_ms": round(latency, 1),
                "second_grader": "oui" if i % 4 == 0 else "",
            })
    finally:
        db.close()

    def rate(key: str) -> str:
        vals = [r[key] for r in rows if r[key] is not None]
        return f"{sum(vals)}/{len(vals)} ({100 * sum(vals) / len(vals):.0f} %)" if vals else "n/a"

    lat = [r["latency_ms"] for r in rows]
    summary = {
        "questions": len(rows),
        "k": args.k,
        "generator": "LLM" if get_settings().openai_api_key else "extractif local (sans LLM)",
        "retrieval_hit_at_k": rate("retrieval_hit"),
        "citation_accuracy": rate("citation_ok"),
        "refusal_accuracy": rate("refusal_ok"),
        "content_hint": rate("content_hint"),
        "latency_median_ms": round(statistics.median(lat), 1) if lat else 0,
        "latency_p95_ms": round(percentile(lat, 95), 1),
    }
    out_dir = ROOT / "eval"
    stamp = date.today().isoformat()
    (out_dir / f"results-{stamp}.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (out_dir / f"grading-{stamp}.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["id", "type", "question", "reponse", "sources_citees", "refus", "evaluateur_1 (C/P/I)",
                    "second_grader", "evaluateur_2 (C/P/I)", "commentaire"])
        for r in rows:
            w.writerow([r["id"], r["type"], r["question"], r["answer"].replace("\n", " "), ", ".join(r["cited"]),
                        "oui" if r["refused"] else "non", "", r["second_grader"], "", ""])
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for r in rows:
        flag = "OK " if r["refusal_ok"] and r["retrieval_hit"] is not False else "!! "
        print(f"{flag}{r['id']} hit={r['retrieval_hit']} cite={r['citation_ok']} refus={r['refused']} "
              f"{r['latency_ms']} ms  {r['question'][:60]}")


if __name__ == "__main__":
    main()
