"""Archive research metadata and hashes without duplicating large output files."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from datetime import datetime, timezone

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def archive(study, directory, cache=None):
    root = Path("research_history") / study
    root.mkdir(parents=True, exist_ok=True)
    directory = Path(directory)
    files = {str(p.relative_to(directory)): digest(p) for p in sorted(directory.rglob("*"))
             if p.is_file() and (study != "valuation" or p.parent == directory)}
    if not files:
        raise RuntimeError("No research results")
    raw = {str(p.relative_to(cache)): digest(p) for p in sorted(Path(cache).rglob("*")) if p.is_file()} if cache else {}
    code = {str(p): digest(p) for p in sorted(Path("src").glob("*.py"))}
    record = {"study": study, "outputs": files, "raw_input_hashes": raw, "code": code}
    key = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
    target = root / (key + ".json")
    if not target.exists():
        record.update(run_id=os.getenv("GITHUB_RUN_ID"), run_attempt=os.getenv("GITHUB_RUN_ATTEMPT"),
                      source_commit=os.getenv("GITHUB_SHA"), recorded_utc=datetime.now(timezone.utc).isoformat())
        target.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return target

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("study", choices=["valuation", "index_mix"])
    p.add_argument("directory")
    p.add_argument("--cache")
    a = p.parse_args()
    print(archive(a.study, a.directory, a.cache))
