import ipaddress
import json

import pytest

from aeroloop_subnet.forward_round import DEFAULT_VALIDATOR_HOTKEY_SS58
from aeroloop_subnet.miner_discovery import discover, main, public_endpoint

PUBLIC_IP = "137.66.7.96"


def neuron(uid, hotkey, ip=None, port=None):
    axon = {} if ip is None else {"ip": ip, "port": port}
    return {"uid": uid, "hotkey": hotkey, "raw": {"axon_info": axon}, "stake": "0"}


def approved_entry(uid, hotkey, url, miner_id=None):
    return {"id": miner_id or f"miner-{uid}", "uid": uid, "hotkey": hotkey, "url": url}


def test_public_endpoint_accepts_canonical_global():
    assert public_endpoint(f"http://{PUBLIC_IP}:8917") == f"http://{PUBLIC_IP}:8917"


@pytest.mark.parametrize("url", [
    "http://10.0.0.5:8917",           # private
    "http://192.168.1.9:8917",        # private
    "http://169.254.1.1:8917",        # link-local
    "http://224.0.0.1:8917",          # multicast
    "http://127.0.0.1:8917",          # loopback not global
    "https://137.66.7.96:8917",       # wrong scheme
    "http://miner.example.com:8917",  # domain
    "http://user:pw@137.66.7.96:8917",  # userinfo
    "http://137.66.7.96:8917/path",   # path
    "http://137.66.7.96:8917?x=1",    # query
    "http://137.66.7.96",             # missing port
    "http://137.66.7.96:80/",         # non-canonical trailing slash
    "http://137.066.7.96:8917",       # non-canonical octets parse as domain
])
def test_public_endpoint_rejects_noncanonical(url):
    with pytest.raises(ValueError):
        public_endpoint(url)


def test_discover_unknown_valid_neuron_goes_to_review_not_eligible():
    neurons = [
        neuron(0, DEFAULT_VALIDATOR_HOTKEY_SS58, int(ipaddress.IPv4Address("1.2.3.4")), 8917),
        neuron(5, "hk5", int(ipaddress.IPv4Address(PUBLIC_IP)), 8917),
        neuron(6, "hk6", str(int(ipaddress.IPv4Address("203.0.113.7"))), 9000),  # reserved doc range
    ]
    result = discover(neurons, [])
    assert result["network"] == "test" and result["netuid"] == 778
    assert result["eligible"] == []
    assert result["errors"] == []
    reasons = {row["uid"]: row["reason"] for row in result["review"]}
    assert reasons[0] == "validator identity"
    assert "unknown" in reasons[5]
    assert "not a global" in reasons[6]


def test_discover_invalid_axons_and_duplicates_reviewed():
    base_ip = int(ipaddress.IPv4Address(PUBLIC_IP))
    neurons = [
        neuron(5, "hk5", base_ip, 8917),
        neuron(6, "hk6", None, None),                     # missing axon
        neuron(7, "hk7", base_ip, 8917),                  # duplicate endpoint
        neuron(8, "hk5", base_ip + 1, 8000),              # duplicate hotkey
        neuron(5, "hk9", base_ip + 2, 8000),              # duplicate uid
        neuron(9, "hk9", base_ip + 3, 0),                 # bad port
        {"uid": "x", "hotkey": "hk10"},                   # malformed uid
    ]
    result = discover(neurons, [])
    assert result["eligible"] == [] and result["errors"] == []

    def reasons(uid):
        return [row["reason"] for row in result["review"] if row["uid"] == uid]

    assert len(reasons(5)) == 2
    assert all("duplicate" in r for r in reasons(5))   # BOTH uid-5 records held
    assert any("invalid axon" in r for r in reasons(6))
    assert any("duplicate" in r for r in reasons(7))   # duplicate endpoint vs uid5
    assert any("duplicate" in r for r in reasons(8))   # duplicate hotkey vs uid5
    assert any("invalid axon" in r for r in reasons(9))
    assert any(row["uid"] is None for row in result["review"])


def test_discover_approved_exact_match_eligible_sorted():
    neurons = [
        neuron(9, "hk9", int(ipaddress.IPv4Address("8.8.8.8")), 8080),
        neuron(5, "hk5", int(ipaddress.IPv4Address(PUBLIC_IP)), 8917),
    ]
    approved = [
        approved_entry(9, "hk9", "http://8.8.8.8:8080"),
        approved_entry(5, "hk5", f"http://{PUBLIC_IP}:8917"),
    ]
    result = discover(neurons, approved)
    assert result["errors"] == []
    assert [row["uid"] for row in result["eligible"]] == [5, 9]
    assert result["eligible"][0]["url"] == f"http://{PUBLIC_IP}:8917"
    assert result["review"] == []


def test_discover_approved_drift_and_missing_rows_fail():
    ip = int(ipaddress.IPv4Address(PUBLIC_IP))
    neurons = [neuron(5, "hk5", ip, 8917)]
    bad_hotkey = discover(neurons, [approved_entry(5, "hk-other", f"http://{PUBLIC_IP}:8917")])
    assert any("hotkey" in e for e in bad_hotkey["errors"]) and bad_hotkey["eligible"] == []
    bad_url = discover(neurons, [approved_entry(5, "hk5", f"http://{PUBLIC_IP}:9000")])
    assert any("url" in e for e in bad_url["errors"]) and bad_url["eligible"] == []
    missing = discover(neurons, [approved_entry(42, "hk42", "http://8.8.8.8:8000")])
    assert any("no valid chain neuron" in e for e in missing["errors"]) and missing["eligible"] == []


def test_first_record_of_duplicate_never_admitted_in_either_order():
    ip = int(ipaddress.IPv4Address(PUBLIC_IP))
    for neurons in (
        [neuron(5, "hk5", ip, 8917), neuron(6, "hk6", ip, 8917)],      # dup endpoint
        [neuron(6, "hk6", ip, 8917), neuron(5, "hk5", ip, 8917)],
        [neuron(5, "hk5", ip, 8917), neuron(5, "hk9", ip + 1, 8000)],  # dup uid
        [neuron(5, "hk9", ip + 1, 8000), neuron(5, "hk5", ip, 8917)],
        [neuron(5, "hk5", ip, 8917), neuron(7, "hk5", ip + 2, 8000)],  # dup hotkey
        [neuron(7, "hk5", ip + 2, 8000), neuron(5, "hk5", ip, 8917)],
    ):
        result = discover(neurons, [approved_entry(5, "hk5", f"http://{PUBLIC_IP}:8917")])
        assert result["errors"], neurons
        assert result["eligible"] == []
        assert all("duplicate" in r["reason"] for r in result["review"])


def test_mixed_valid_and_drifted_approval_yields_no_partial_list():
    ip = int(ipaddress.IPv4Address(PUBLIC_IP))
    neurons = [neuron(5, "hk5", ip, 8917), neuron(9, "hk9", ip + 1, 8000)]
    approved = [
        approved_entry(5, "hk5", f"http://{PUBLIC_IP}:8917"),          # exact match
        approved_entry(9, "hk9", "http://203.0.113.9:8000"),           # drifted url
    ]
    result = discover(neurons, approved)
    assert result["errors"] and result["eligible"] == []


def test_bad_raw_port_zero_and_float_axons_reviewed():
    ip = int(ipaddress.IPv4Address(PUBLIC_IP))
    neurons = [
        {"uid": 5, "hotkey": "hk5", "raw": "junk"},     # invalid raw
        neuron(6, "hk6", ip, 0),                        # port 0
        neuron(7, "hk7", ip, 8917.0),                   # float port
        neuron(8, "hk8", ip + 1, 8000),
    ]
    neurons[3]["raw"]["axon_info"]["ip_type"] = 6       # IPv6 axon
    result = discover(neurons, [])
    assert result["eligible"] == []
    for uid in (5, 6, 7, 8):
        assert any(row["uid"] == uid and "invalid axon" in row["reason"]
                   for row in result["review"])


def test_discover_approved_duplicate_ids_fail():
    neurons = [neuron(5, "hk5", int(ipaddress.IPv4Address(PUBLIC_IP)), 8917)]
    dup_ids = discover(neurons, [
        approved_entry(5, "hk5", f"http://{PUBLIC_IP}:8917", "dup"),
        approved_entry(5, "hk5", f"http://{PUBLIC_IP}:8917", "dup"),
    ])
    assert any("approved" in e for e in dup_ids["errors"]) and dup_ids["eligible"] == []


def test_cli_offline_neurons_and_out_file(tmp_path, capsys):
    neurons_path = tmp_path / "neurons.json"
    approved_path = tmp_path / "approved.json"
    out_path = tmp_path / "miners.json"
    neurons_path.write_text(json.dumps([
        neuron(5, "hk5", int(ipaddress.IPv4Address(PUBLIC_IP)), 8917),
        neuron(6, "hk6", int(ipaddress.IPv4Address("8.8.4.4")), 8000),
    ]))
    approved_path.write_text(json.dumps([approved_entry(5, "hk5", f"http://{PUBLIC_IP}:8917")]))

    assert main(["--neurons", str(neurons_path), "--approved", str(approved_path),
                 "--out", str(out_path)]) == 0
    result = json.loads(out_path.read_text())
    assert result == [{"id": "miner-5", "uid": 5, "hotkey": "hk5", "url": f"http://{PUBLIC_IP}:8917"}]
    printed = json.loads(capsys.readouterr().out)
    assert printed["status"] == "ok" and {r["uid"] for r in printed["review"]} == {6}

    # never overwrites
    assert main(["--neurons", str(neurons_path), "--approved", str(approved_path),
                 "--out", str(out_path)]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert printed["status"] == "error" and printed["eligible"]
    assert json.loads(out_path.read_text()) == result


def test_cli_no_out_without_approved_and_drift_blocks_write(tmp_path, capsys):
    neurons_path = tmp_path / "neurons.json"
    out_path = tmp_path / "miners.json"
    neurons_path.write_text(json.dumps([
        neuron(5, "hk5", int(ipaddress.IPv4Address(PUBLIC_IP)), 8917),
    ]))
    assert main(["--neurons", str(neurons_path), "--out", str(out_path)]) == 1
    assert not out_path.exists()
    capsys.readouterr()

    approved_path = tmp_path / "approved.json"
    approved_path.write_text(json.dumps([approved_entry(5, "hk5", "http://8.8.8.8:8000")]))
    assert main(["--neurons", str(neurons_path), "--approved", str(approved_path),
                 "--out", str(out_path)]) == 1
    assert not out_path.exists()
    assert "error" in json.loads(capsys.readouterr().out)["status"]


def test_discovery_preserves_approved_operator_label():
    neurons = [neuron(5, "hk5", int(ipaddress.IPv4Address(PUBLIC_IP)), 8917)]
    approved = [{
        **approved_entry(5, "hk5", f"http://{PUBLIC_IP}:8917"),
        "operator": "independent-op",
    }]

    result = discover(neurons, approved)

    assert result["errors"] == []
    assert result["eligible"][0]["operator"] == "independent-op"


def test_approved_operator_labels_must_be_unique_and_non_empty():
    neurons = [
        neuron(5, "hk5", int(ipaddress.IPv4Address(PUBLIC_IP)), 8917),
        neuron(6, "hk6", int(ipaddress.IPv4Address("8.8.8.8")), 8080),
    ]
    approved = [
        {**approved_entry(5, "hk5", f"http://{PUBLIC_IP}:8917"), "operator": "same"},
        {**approved_entry(6, "hk6", "http://8.8.8.8:8080"), "operator": "same"},
    ]
    result = discover(neurons, approved)
    assert result["eligible"] == []
    assert any("duplicate approved operator" in error for error in result["errors"])

    approved[1]["operator"] = " "
    result = discover(neurons, approved)
    assert result["eligible"] == []
    assert any("operator must be a non-empty string" in error for error in result["errors"])
