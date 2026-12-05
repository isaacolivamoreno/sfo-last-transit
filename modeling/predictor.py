"""Portable inference. Schedule lookup belongs to the transit team, not this API."""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from catch_model import FORBIDDEN


class TransitCatchPredictor:
    def __init__(self, folder=None):
        folder = Path(folder) if folder else Path(__file__).resolve().parent
        self.manifest = json.loads((folder / "manifest.json").read_text())
        self.model = joblib.load(folder / "model.joblib")
        self.scenarios = {tuple(x) for x in self.manifest["supported_scenarios"]}

    def predict(self, booking_rows):
        data = booking_rows.copy()
        required = ["FL_DATE", "OP_UNIQUE_CARRIER", "ORIGIN", "CRS_DEP_TIME", "CRS_ARR_TIME",
                    "CRS_ELAPSED_TIME", "allowable_delay_minutes", "destination_id",
                    "minimum_transfer_minutes", "gate_to_platform_minutes"]
        if not set(required).issubset(data.columns):
            raise ValueError(f"Missing input fields: {set(required)-set(data.columns)}")
        if FORBIDDEN.intersection(data.columns) or any(c.startswith("actual_") for c in data.columns):
            raise ValueError("Do not pass realized outcomes to booking-time inference.")
        data["flight_date"] = pd.to_datetime(data.FL_DATE, errors="raise").dt.normalize()
        if data[required].isna().any().any():
            raise ValueError("Booking fields must not be missing.")
        for column in ["CRS_ELAPSED_TIME", "allowable_delay_minutes", "minimum_transfer_minutes", "gate_to_platform_minutes"]:
            data[column] = pd.to_numeric(data[column], errors="raise")
            if not np.isfinite(data[column]).all():
                raise ValueError("Nonfinite numeric booking field.")
        if (data.CRS_ELAPSED_TIME <= 0).any():
            raise ValueError("Scheduled elapsed time must be positive.")
        for row in data.itertuples():
            if (row.destination_id, row.minimum_transfer_minutes, row.gate_to_platform_minutes) not in self.scenarios:
                raise ValueError("Scenario outside the validated handoff scope.")
            for field in [row.CRS_DEP_TIME, row.CRS_ARR_TIME]:
                x = float(field)
                if not x.is_integer() or not ((0 <= x//100 <= 23 and 0 <= x%100 <= 59) or x == 2400):
                    raise ValueError("Clock must be local HHMM, not minutes or a datetime string.")
        p = self.model.predict(data)
        output = pd.DataFrame(index=data.index)
        if "flight_id" in data:
            output["flight_id"] = data.flight_id
        output["catch_probability"] = p
        output["miss_probability"] = 1-p
        if hasattr(self.model, "preprocessor"):
            encoder = self.model.preprocessor.named_transformers_["cat"]
            output["unseen_carrier"] = ~data.OP_UNIQUE_CARRIER.astype(str).isin(encoder.categories_[0])
            output["unseen_origin"] = ~data.ORIGIN.astype(str).isin(encoder.categories_[1])
        output["scope"] = "verified regular arrival; scheduled transit; assumed airport duration"
        return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model-dir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    d = pd.read_csv(args.input, dtype={"CRS_DEP_TIME": "string", "CRS_ARR_TIME": "string"})
    TransitCatchPredictor(args.model_dir).predict(d).to_csv(args.output, index=False)


if __name__ == "__main__":
    main()
