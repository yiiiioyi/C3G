from pathlib import Path
import json

from c3g.experiments.f5_task5_family_evaluation import run


if __name__ == "__main__":
    print(json.dumps(run(Path(__file__).resolve().parents[1]), sort_keys=True))
