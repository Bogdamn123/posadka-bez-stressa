"""Export the offline mobile demo from the shared project data."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "posadka-core" / "src"))

from posadka_core.data import DEMO_BOOKING, DEMO_CHANGED_GATE, FLIGHT, HELP_PHONE_HREF
from posadka_core.terminal import build_route, terminal_payload


def time_label(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


terminal = terminal_payload()
gates = (FLIGHT.gate, DEMO_CHANGED_GATE)
payload = {
    "booking": DEMO_BOOKING,
    "alternative_gate": DEMO_CHANGED_GATE,
    "phone": HELP_PHONE_HREF,
    "flight": {
        "origin": FLIGHT.origin,
        "destination": FLIGHT.destination,
        "flight_number": FLIGHT.number,
        "board_time": time_label(FLIGHT.board),
        "dep_time": time_label(FLIGHT.dep),
        "gate": FLIGHT.gate,
        "desk": FLIGHT.desk,
    },
    "terminal": terminal,
    "routes": {
        gate: {
            node["id"]: build_route(node["id"], f"gate_{gate}")
            for node in terminal["nodes"]
            if node["kind"] != "stairs"
        }
        for gate in gates
    },
}

Path(__file__).with_name("demo.json").write_text(
    json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
)
