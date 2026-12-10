import argparse
import hashlib
import time
from pathlib import Path
from src import agent, agent_v2, baseline
from src.paper_loader import ROOT, load_paper, read_jsonl, write_jsonl
from src.retrieval import Index
from src.validation import validate_rows

V1_FILES = ["run.py", "src/agent.py", "src/baseline.py", "src/model.py", "src/retrieval.py", "src/paper_loader.py", "src/validation.py"]
V2_FILES = ["run.py", "src/agent_v2.py", "src/yandex_client.py", "src/retrieval.py", "src/paper_loader.py", "src/validation.py"]


def main():
    parser = argparse.ArgumentParser(description="Check claims against the cited paper.")
    parser.add_argument("--method", choices=["baseline", "agent", "baseline_v2", "agent_v2"], required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--log", type=Path)
    parser.add_argument("--model-path", help="Local directory containing the pinned Hugging Face model")
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    records = read_jsonl(args.input)
    validate_rows("input", records)
    log = args.log or ROOT / "logs" / (args.output.stem + ".jsonl")
    if args.output.resolve() in {args.input.resolve(), log.resolve()} or args.input.resolve() == log.resolve():
        parser.error("Choose different paths for inputs, logs and predictions.")
    v2 = args.method.endswith("_v2")
    if v2:
        from src.yandex_client import YandexClient
        model = YandexClient()
        source_files = V2_FILES
    else:
        from src.model import Verifier
        model = Verifier(args.model_path, args.threads)
        source_files = V1_FILES
    version = hashlib.sha256(b"\0".join((ROOT / path).read_bytes() for path in source_files)).hexdigest()
    outputs, logs, indices = [], [], {}
    for record in records:
        started = time.perf_counter()
        path = record["article_path"]
        if path not in indices:
            paper = load_paper(record)
            indices[path] = (Index(paper["blocks"]), hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), paper)
        index, paper_hash, paper = indices[path]
        key = record["instance_id"]
        if args.method == "agent_v2":
            out, trace = agent_v2.run(model, index, record["claim"]["text"], key, agent_v2.locate_pdf(paper))
        elif args.method == "baseline_v2":
            out, trace = agent_v2.run_baseline(model, index, record["claim"]["text"], key, agent_v2.locate_pdf(paper))
        else:
            method = agent if args.method == "agent" else baseline
            out, trace = method.run(model, index, record["claim"]["text"], key)
        validate_rows("prediction", [out], [record])
        outputs.append(out)
        logs.append({
            "instance_id": key,
            "method": args.method,
            "settings": model.settings,
            "code_sha256": version,
            "paper_sha256": paper_hash,
            "available_blocks": len(index.blocks),
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            **trace,
        })
        print(f"{key}: {out['verdict']} ({logs[-1]['elapsed_seconds']} s)", flush=True)
    write_jsonl(args.output, outputs)
    write_jsonl(log, logs)


if __name__ == "__main__":
    main()
