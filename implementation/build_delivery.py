from __future__ import annotations

import argparse
import atexit
import csv
import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent
REQUIRED = {"README.txt", "incidents.csv", "search_requests.csv", "search_terms.csv"}


def run(command: list[str], *, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(command, input=stdin, text=True, capture_output=True, timeout=300)
    if completed.returncode:
        raise RuntimeError(completed.stdout + completed.stderr)
    return completed


def psql(psql_bin: str, database_url: str) -> list[str]:
    return [psql_bin, "--dbname", database_url, "-X", "--set", "ON_ERROR_STOP=1"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def unique(rows: list[dict[str, str]], key: str, label: str) -> None:
    values = [row.get(key, "") for row in rows]
    if not values or any(not value for value in values) or any(count > 1 for count in Counter(values).values()):
        raise ValueError(f"{label}业务键缺失或重复")


def literal(value: object) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def export(psql_bin: str, database_url: str, query: str, path: Path) -> None:
    completed = run(psql(psql_bin, database_url) + ["--quiet", "--command", f"COPY ({query}) TO STDOUT WITH(FORMAT CSV,HEADER TRUE)"])
    path.write_text(completed.stdout, encoding="utf-8", newline="")


def scalar(psql_bin: str, database_url: str, query: str) -> str:
    return run(psql(psql_bin, database_url) + ["--tuples-only", "--no-align", "--command", query]).stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--psql", required=True)
    parser.add_argument("--database-url", required=True)
    args = parser.parse_args()
    input_root = Path(args.input).resolve()
    output = Path(args.output).resolve()
    if output.exists():
        shutil.rmtree(output)
    complete = {"value": False}

    def cleanup() -> None:
        if not complete["value"] and output.exists():
            shutil.rmtree(output)
    atexit.register(cleanup)

    present = {path.relative_to(input_root).as_posix() for path in input_root.rglob("*") if path.is_file()}
    if present != REQUIRED:
        raise ValueError("交接材料集合发生变化")
    incidents = read_csv(input_root / "incidents.csv")
    requests = read_csv(input_root / "search_requests.csv")
    terms = read_csv(input_root / "search_terms.csv")
    unique(incidents, "incident_id", "事件")
    unique(requests, "request_id", "检索请求")
    term_keys = [(row.get("concept_group", ""), row.get("term", "")) for row in terms]
    if not term_keys or any(not all(item) for item in term_keys) or len(term_keys) != len(set(term_keys)):
        raise ValueError("检索词业务键缺失或重复")
    groups = {group for group, _ in term_keys}
    if any(row["concept_group"] not in groups for row in requests):
        raise ValueError("检索请求引用了未知词组")

    output.mkdir(parents=True)
    sql_dir = output / "sql"
    tools_dir = output / "tools"
    results = output / "results"
    sql_dir.mkdir()
    tools_dir.mkdir()
    results.mkdir()
    solution = ROOT / "solution.sql"
    shutil.copy2(solution, sql_dir / "solution.sql")
    shutil.copy2(Path(__file__).resolve(), tools_dir / "build_delivery.py")

    statements = ["DROP SCHEMA IF EXISTS incident_search CASCADE;", solution.read_text(encoding="utf-8")]
    for row in incidents:
        statements.append("INSERT INTO incident_search.incidents(incident_id,occurred_at,service,region,severity,title,tags,body) VALUES(" + ",".join([
            literal(row["incident_id"]), literal(row["occurred_at"]) + "::timestamptz", literal(row["service"]), literal(row["region"]), str(int(row["severity"])), literal(row["title"]), literal(row["tags"]), literal(row["body"]),
        ]) + ");")
    for row in requests:
        statements.append("INSERT INTO incident_search.search_requests VALUES(" + ",".join([
            literal(row["request_id"]), literal(row["queue_owner"]), literal(row["required_phrase"]), literal(row["concept_group"]), literal(row["excluded_term"]), literal(row["region"]), str(int(row["min_severity"])), literal(row["since_utc"]) + "::timestamptz", str(int(row["result_limit"])),
        ]) + ");")
    for row in terms:
        statements.append("INSERT INTO incident_search.search_terms VALUES(" + literal(row["concept_group"]) + "," + literal(row["term"]) + ");")
    run(psql(args.psql, args.database_url), stdin="BEGIN;\n" + "\n".join(statements) + "\nCOMMIT;\n")

    export(args.psql, args.database_url,
        "SELECT request_id,queue_owner,queue_order,incident_id,occurred_at,service,region,severity,priority_score,headline FROM incident_search.search_queue ORDER BY request_id,queue_order",
        results / "search_queue.csv")
    export(args.psql, args.database_url,
        "SELECT request_id,queue_owner,incident_id,phrase_match,concept_match,exclusion_clear,region_ok,severity_ok,time_ok,final_match FROM incident_search.search_review ORDER BY request_id,incident_id",
        results / "search_review.csv")
    export(args.psql, args.database_url,
        "SELECT t.concept_group,t.term,to_tsvector('english',t.term)::text AS normalized_term,(SELECT count(*) FROM incident_search.incidents i WHERE i.search_vector @@ plainto_tsquery('english',t.term)) AS incident_hits FROM incident_search.search_terms t ORDER BY t.concept_group,t.term",
        results / "search_terms.csv")
    export(args.psql, args.database_url,
        "SELECT schemaname,tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='incident_search' AND indexname='incidents_search_gin'",
        results / "index_summary.csv")
    request_status = json.loads(scalar(args.psql, args.database_url,
        "SELECT json_object_agg(request_id,json_build_object('queue_owner',queue_owner,'candidate_count',(SELECT count(*) FROM incident_search.search_review v WHERE v.request_id=q.request_id),'queued_count',(SELECT count(*) FROM incident_search.search_queue k WHERE k.request_id=q.request_id))) FROM incident_search.search_requests q"))
    (results / "queue_summary.json").write_text(json.dumps(request_status, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if any(value["queued_count"] == 0 for value in request_status.values()):
        raise ValueError("检索请求没有形成值班队列")
    (output / "README.txt").write_text(
        "这份材料交给当班负责人继续安排事件调查。sql保存数据库对象，tools保存本地构建入口，results中的search_queue.csv是可分派队列，search_review.csv保留文本候选没有入队的原因。\n\n"
        "search_terms.csv说明词表在PostgreSQL中的归一结果，index_summary.csv记录当前GIN索引定义。queue_summary.json按检索请求汇总候选数和入队数，便于交接班时发现空队列。\n",
        encoding="utf-8",
    )
    complete["value"] = True


if __name__ == "__main__":
    main()
