from pathlib import Path
import tempfile
import pandas as pd
from clean_sales import clean_file

def test_pipeline_properties_and_idempotency():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / "input.csv"
        output = root / "out"
        pd.DataFrame([
            {"sale_id":"1", "date":"2025-01-01", "quantity":"2", "price":"10,50", "status":" PAID "},
            {"sale_id":"1", "date":"2025-01-02", "quantity":"1", "price":"20", "status":"paid"},
            {"sale_id":"3", "date":"bad-date", "quantity":"1", "price":"10", "status":"paid"},
            {"sale_id":"4", "date":"2025-01-04", "quantity":"0", "price":"-1", "status":"unknown"},
        ]).to_csv(source, index=False)

        first = clean_file(source, output)
        first_bytes = {p.name: p.read_bytes() for p in output.iterdir()}
        second = clean_file(source, output)
        second_bytes = {p.name: p.read_bytes() for p in output.iterdir()}

        assert first == second
        assert first_bytes == second_bytes
        assert first["input"] == first["clean"] + first["duplicates"] + first["quarantine"]
        clean = pd.read_csv(output / "sales.csv")
        assert clean["sale_id"].is_unique
        assert (clean["price"] >= 0).all()
        assert (clean["quantity"] > 0).all()
        assert len(clean) == 1
        assert first["duplicates"] == 1
        assert first["quarantine"] == 2
