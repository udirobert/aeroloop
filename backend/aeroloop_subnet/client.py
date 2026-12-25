"""HTTP client boundary used by validators to query correction miners."""
from __future__ import annotations

import asyncio
import time
from typing import Callable, Dict, List, Mapping, Optional, Tuple, Union

import httpx

from .protocol import CorrectionChallenge, CorrectionResponse

HeaderFactory = Callable[[str, str, bytes], Dict[str, str]]


def btauth_header_factory(wallet: object, receiver_ss58: str) -> HeaderFactory:
    """Return a header factory that signs each exact request body with btauth/1."""
    import bittensor as bt

    def sign(method: str, path: str, body: bytes) -> Dict[str, str]:
        return bt.http_auth.sign(wallet, method=method, path=path, body=body, receiver_ss58=receiver_ss58)

    return sign


async def query_miner(
    base_url: str,
    challenge: CorrectionChallenge,
    timeout: float = 10.0,
    transport: Optional[httpx.AsyncBaseTransport] = None,
    header_factory: Optional[HeaderFactory] = None,
) -> Tuple[CorrectionResponse, int]:
    """POST one challenge and return `(validated_response, latency_ms)`.

    `header_factory(method, path, body)` is the seam where btauth/1 signing is
    added once wallet keys exist; the offline fixture path leaves it unset.
    """
    body = challenge.model_dump_json().encode("utf-8")
    path = "/correct"
    headers = {"content-type": "application/json"}
    if header_factory is not None:
        headers.update(header_factory("POST", path, body))
    started = time.monotonic()
    async with httpx.AsyncClient(base_url=base_url, timeout=timeout, transport=transport) as client:
        response = await client.post(path, content=body, headers=headers)
    latency_ms = round((time.monotonic() - started) * 1000)
    response.raise_for_status()
    return CorrectionResponse.model_validate(response.json()), latency_ms


async def query_miners(
    endpoints: Mapping[str, str],
    challenge: CorrectionChallenge,
    timeout: float = 10.0,
    transport: Optional[httpx.AsyncBaseTransport] = None,
    header_factories: Optional[Mapping[str, HeaderFactory]] = None,
) -> List[Tuple[str, Union[CorrectionResponse, Exception]]]:
    """Fan one challenge out to miners concurrently.

    Returns `(miner_id, response_or_exception)` pairs so validator evidence can
    preserve non-responses instead of silently dropping them.
    """
    async def one(miner_id: str, base_url: str):
        try:
            factory = header_factories.get(miner_id) if header_factories else None
            response, _ = await query_miner(
                base_url, challenge, timeout=timeout, transport=transport, header_factory=factory,
            )
            return miner_id, response
        except Exception as exc:
            return miner_id, exc

    return await asyncio.gather(*(one(miner_id, url) for miner_id, url in endpoints.items()))
