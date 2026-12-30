"""AeroLoop MCP server — exposes the public evidence API as agent tools.

Thin stdio wrapper over the HTTPS API; holds no keys and reads no database.
Run locally, pointed at the public deployment (or a local backend):

    pip install 'mcp[cli]'           # optional extra, not in requirements.txt
    python mcp_server.py             # stdio transport

Register with an MCP-capable agent (Claude Desktop, Devin, ...) as a stdio
server. Tools mirror the public endpoints exactly — the server adds nothing
the API does not already publish.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

BASE = os.environ.get("AEROLOOP_API_BASE", "https://aeroloop.fly.dev").rstrip("/")


def _get(path: str, params: Optional[Dict[str, Any]] = None) -> Any:
    qs = f"?{urllib.parse.urlencode(params)}" if params else ""
    req = urllib.request.Request(
        f"{BASE}{path}{qs}", headers={"User-Agent": "aeroloop-mcp/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read())


def _post(path: str, payload: Dict[str, Any]) -> Any:
    req = urllib.request.Request(
        f"{BASE}{path}", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "User-Agent": "aeroloop-mcp/1.0"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read())


def lookup_locality(place: Optional[str] = None,
                    lat: Optional[float] = None,
                    lon: Optional[float] = None) -> Dict[str, Any]:
    """What air-quality evidence does AeroLoop have near a place?

    Returns an honest three-state coverage verdict (verified / ingredients /
    none), nearest audited sensors, nearest reference monitors and nearest
    low-cost sensors with distances. 'none' is a valid, common answer — do
    not present it as an error."""
    params: Dict[str, Any] = {}
    if lat is not None and lon is not None:
        params.update(lat=lat, lon=lon)
    elif place:
        params["place"] = place
    else:
        return {"error": "pass place, or lat and lon"}
    return _get("/api/locality", params)


def get_sensor_audits(species: Optional[str] = None) -> Any:
    """Latest holdout audit per sensor: raw vs corrected error against
    reference monitors. Negative results (correction lost) are real evidence,
    not failures of the system."""
    return _get("/sensor-trust", {"species": species} if species else None)


def get_demand_map() -> Dict[str, Any]:
    """Public map of where people have requested verification, aggregated to
    ~25 km cells. Sparse is the honest state — the service is new."""
    return _get("/api/nudges")


def nudge(lat: float, lon: float, place_label: Optional[str] = None,
          context: Optional[str] = None) -> Dict[str, Any]:
    """Record demand for verification at a location. Counted publicly on the
    demand map. Never include anyone's email without their explicit request."""
    return _post("/api/nudges", {"lat": lat, "lon": lon,
                                 "place_label": place_label, "context": context})


def get_recent_commitments() -> Any:
    """Recent correction commitments — committed before the truth existed —
    each with its verification status."""
    return _get("/commitments/recent")


def main() -> None:
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("aeroloop", instructions=(
        "AeroLoop is the independent auditor for air-quality data: corrections "
        "are committed before reference truth exists and scored on held-out "
        "hours. Use lookup_locality for anything place-based; negative results "
        "are honest evidence, not errors."))
    server.tool()(lookup_locality)
    server.tool()(get_sensor_audits)
    server.tool()(get_demand_map)
    server.tool()(nudge)
    server.tool()(get_recent_commitments)
    server.run()


if __name__ == "__main__":
    main()
