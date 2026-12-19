"""Check ranked civil recommendations on a local release with cached model weights."""

import os
import sys
from pathlib import Path

from speccipher.api.app import create_app
from speccipher.config.settings import Settings
from speccipher.services.container import ApplicationContainer

CASES = [
    (
        "IS 1893 (Part 1):2016",
        "Criteria for earthquake resistant design of structures, general provisions",
    ),
    ("IS 875 (Part 3):2015", "Wind loads on buildings and structures"),
    (
        "IS 13920:2016",
        "Ductile detailing of reinforced concrete structures subjected to seismic forces",
    ),
    ("IS 2062 (Part 1):2025", "Hot rolled medium and high tensile structural steel"),
    ("IS 383:2016", "Coarse and fine aggregate for concrete"),
    ("IS 10262:2019", "Concrete mix proportioning guidelines"),
    ("IS 3370 (Part 1):2021", "Concrete structures for retaining aqueous liquids"),
    ("IS 456", "Plain and reinforced concrete code of practice"),
    ("IS 800", "General construction in steel code of practice"),
    ("IS 1786", "High strength deformed steel bars and wires for concrete reinforcement"),
    ("IS 2645", "Integral waterproofing compounds for cement mortar and concrete"),
    ("SP 7:2026", "Fire and life safety means of egress in buildings"),
    ("SP 7:2026", "Plumbing services water supply drainage and sanitation"),
    ("IS 1893 (Part 1):2016", "Earthquake resistant design of buildings"),
    ("IS 875 (Part 3):2015", "Design wind speed and wind pressure on roofs"),
    ("IS 13920:2016", "Ductile detailing of reinforced concrete beams and columns"),
    ("IS 2062 (Part 1):2025", "Hot rolled structural steel plates and tensile strength"),
    ("IS 383:2016", "Grading limits for fine aggregates for concrete"),
    ("IS 10262:2019", "Proportioning concrete mixes for target mean strength"),
    ("IS 3370 (Part 1):2021", "Liquid retaining concrete water tanks"),
    ("IS 456", "Nominal cover for reinforced concrete durability"),
    ("IS 800", "Limit state design of steel compression members"),
    ("IS 1786", "Deformed reinforcement bars yield strength and elongation"),
    ("IS 2645", "Waterproofing compound for cement mortar"),
    ("SP 7:2026", "Minimum staircase width and exit requirements for buildings"),
    ("SP 7:2026", "Building services lifts and escalators"),
    ("IS 1893 (Part 1):2016", "IS 1893 (Part 1):2016 seismic design"),
    ("IS 875 (Part 3):2015", "IS 875 (Part 3):2015 wind pressure"),
    ("", "Cloud storage subscription for email backups"),
    ("", "Payroll software subscription"),
    ("", "Organic coffee beans procurement"),
]


def main(pointer: Path) -> int:
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_DEACTIVATE_ASYNC_LOAD"] = "1"
    settings = Settings.from_env(release_path=pointer, embedding_device="cpu", hf_offline=True)
    container = ApplicationContainer(settings, pointer)
    failures = 0
    try:
        client = create_app(container).test_client()
        for expected, phrase in CASES:
            response = client.post("/v1/analyze", json={"requirement": phrase})
            if response.status_code != 200:
                raise RuntimeError(f"{phrase}: HTTP {response.status_code}")
            data = response.get_json()
            results = data["recommendations"]
            codes = [item["standard_id"]["code"] for item in results]
            if expected:
                passed = bool(codes and codes[0] == expected and results[0]["evidence"])
            else:
                passed = not codes and data["result_state"] == "no_match"
            failures += not passed
            print("PASS" if passed else "FAIL", phrase, expected, codes[:3], flush=True)
    finally:
        container.close()
    print("Failures", failures, "of", len(CASES))
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
