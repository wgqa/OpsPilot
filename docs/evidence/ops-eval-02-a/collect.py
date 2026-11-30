"""Export final Domain state in a process separate from the Assistant run."""
from pathlib import Path
import sys

from evidence import collect_outcome, read_json, save


if __name__ == "__main__":
    campaign = Path(sys.argv[1]).resolve(strict=True)
    read_json(campaign / "campaign.json")
    for trial in sorted(campaign.iterdir()):
        if trial.is_dir():
            try:
                collect_outcome(trial)
            except Exception as error:
                save(trial / "collector-error.json", {"type": type(error).__name__, "detail": str(error)})
