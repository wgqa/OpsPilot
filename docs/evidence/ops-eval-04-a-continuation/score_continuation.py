"""Call the pinned Context scorer with the independently frozen continuation scope."""
import argparse
from pathlib import Path
import sys
from unittest.mock import patch

from run_continuation import CAMPAIGN, ROOT, load_inputs
from context_common import need, read_json
import score_context


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    need(not args.out.resolve().is_relative_to(ROOT) and not args.out.exists(), "USE_NEW_EXTERNAL_OUTPUT")
    frozen = load_inputs()
    plan, _, manifest = frozen
    campaign = read_json(args.campaign / "campaign.json")
    need(campaign["campaign_id"] == CAMPAIGN and campaign["cases"] == plan["cases"] and
         campaign["manifest_sha256"] == manifest, "CONTINUATION_SCORE_SCOPE_MISMATCH")
    with patch.object(score_context, "load_inputs", return_value=frozen), patch.object(
            sys, "argv", [str(Path(score_context.__file__)), "--campaign", str(args.campaign), "--out", str(args.out)]):
        return score_context.main()


if __name__ == "__main__":
    raise SystemExit(main())
