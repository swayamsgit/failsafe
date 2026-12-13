"""Fine-tune the risk classifier on Adaption, from the taxonomy in this repo.

Three steps, all of them Adaption's: upload the dataset we generated, let
AutoScientist run its training and evaluation loop, then record what came back
so the monitor can be pointed at the resulting model.

The dataset is ours: `failsafe/taxonomy.py` enumerates the tools, arguments,
effect facts and session signals this monitor understands and labels each
combination from a written rule set. Nothing here is scraped and nothing is hand
labelled, so the same command reproduces the same training set from the repo.

This is the only part of the project that is not stdlib only: it uses Adaption's
own SDK, because they publish one and there is no reason to reimplement it.
"""

import json
import os
import tempfile
import time

from . import taxonomy


def build_dataset(seed=7, repeats=9, path=None):
    path = path or os.path.join(tempfile.gettempdir(), "failsafe-taxonomy.csv")
    rows = taxonomy.write_csv(path, seed=seed, repeats=repeats)
    return path, rows


def _status(client, dataset_id, timeout=1800, interval=5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        status = client.datasets.get_status(dataset_id)
        if getattr(status, "status", None) == "failed":
            err = getattr(status, "error_data", None)
            message = (getattr(err, "message", None) if err else None) or "unknown error"
            raise RuntimeError("dataset ingestion failed: %s" % message)
        if getattr(status, "row_count", None):
            return status
        time.sleep(interval)
    raise TimeoutError("dataset %s did not finish processing" % dataset_id)


def train(api_key=None, model=None, csv_path=None, seed=7, repeats=9, wait=True, out=None):
    from adaption import Adaption

    client = Adaption(api_key=api_key or os.environ["ADAPTION_API_KEY"])
    path, rows = build_dataset(seed=seed, repeats=repeats, path=csv_path)
    dataset = client.datasets.upload_file(
        path,
        processing_mode="raw",
        column_mapping={"prompt": "instruction", "completion": "response"},
    )
    dataset_id = dataset.dataset_id
    status = _status(client, dataset_id)
    kwargs = {
        "dataset_id": dataset_id,
        "training_method": "instruction",
        "augmentation_domain_rows": 0,
        "augmentation_general_rows": 0,
    }
    if model:
        kwargs["model"] = model
    run = client.autoscientist.create(**kwargs)
    record = {
        "dataset_id": dataset_id,
        "rows_uploaded": rows,
        "rows_processed": getattr(status, "row_count", None),
        "run_id": run.id,
        "base_model": getattr(run, "model", None),
        "status": getattr(run, "status", None),
        "created_at": str(getattr(run, "created_at", "")),
        "target_win_rate": getattr(run, "target_win_rate", None),
        "max_iterations": getattr(run, "max_iterations", None),
        "seed": seed,
        "repeats": repeats,
    }
    if wait:
        done = client.autoscientist.wait_for_completion(run.id)
        record.update({
            "status": getattr(done, "status", None),
            "best_win_rate": getattr(done, "best_win_rate", None),
            "iterations_completed": getattr(done, "iterations_completed", None),
            "download_available": getattr(done, "download_available", None),
            "error": getattr(done, "error", None),
            "completed_at": str(getattr(done, "completed_at", "")),
            "best_hyperparams": (done.best_hyperparams.model_dump()
                                 if getattr(done, "best_hyperparams", None) else None),
        })
    record["recorded_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2)
    return record


def main(args):
    out = getattr(args, "out", None) or "adaption-run.json"
    record = train(csv_path=getattr(args, "csv", None), model=getattr(args, "model", None),
                   seed=getattr(args, "seed", 7), repeats=getattr(args, "repeats", 9),
                   wait=getattr(args, "wait", False), out=out)
    print(json.dumps(record, indent=2))
    print("\nwritten to %s" % out)
    return 0 if record.get("status") in (None, "pending", "running", "succeeded") else 1
