"""Which Fabric network the backend talks to: how many hospitals, how many orderer nodes, who must endorse.

Default (nothing set) = the existing two-hospital network, exactly as before (HospitalA and HospitalB, one orderer, both must sign).

To use the N-hospital network from hyperledger-fabric/native-network-multiorg set:
  FABRIC_WORK=/path/to/that/network/work      (the WORK folder of its scripts; FABRIC_MULTIORG_WORK also works)
  FABRIC_NORGS=5  FABRIC_NORDERERS=3  FABRIC_POLICY_K=3     (must match what the scripts were started with; K defaults to a majority)
Port scheme of that network: hospital i (A=0, B=1 ...) peer 7051+1000*i, chaincode server 9999-i; orderer j port 7050+10*j.
"""
import os
import socket
from pathlib import Path

LETTERS = "ABCDEFGH"
CHANNEL = "healthchannel"
CHAINCODE = "healthcare"


def multiorg_work():
    """The N-hospital network is used only when FABRIC_NORGS or FABRIC_NORDERERS is set (work folder: FABRIC_MULTIORG_WORK or FABRIC_WORK)."""
    if not (os.environ.get("FABRIC_NORGS") or os.environ.get("FABRIC_NORDERERS")):
        return None
    w = (os.environ.get("FABRIC_MULTIORG_WORK") or os.environ.get("FABRIC_WORK") or "").strip()
    return Path(w) if w else None


def counts():
    """(number of hospitals, number of orderer nodes, hospitals that must endorse a write)"""
    if multiorg_work() is None:
        return 2, 1, 2
    n = max(2, min(8, int(os.environ.get("FABRIC_NORGS", "5"))))
    o = max(1, min(7, int(os.environ.get("FABRIC_NORDERERS", "3"))))
    k = max(1, min(n, int(os.environ.get("FABRIC_POLICY_K", str(n // 2 + 1)))))
    return n, o, k


def tcp_ok(addr: str, timeout: float = 1.0) -> bool:
    host, port = addr.rsplit(":", 1)
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def build_orgs(legacy_orgs: dict) -> dict:
    """Organisation settings keyed "Hospital A", "Hospital B" ... Legacy mode returns the given two unchanged."""
    work = multiorg_work()
    if work is None:
        return legacy_orgs
    n, _, _ = counts()
    crypto = work / "crypto"
    orgs = {}
    for i in range(n):
        L, low = LETTERS[i], LETTERS[i].lower()
        dom = f"hospital{low}.example.com"
        orgs[f"Hospital {L}"] = {
            "cfg": work / "cfg",
            "msp": f"Hospital{L}MSP",
            "address": f"127.0.0.1:{7051 + 1000 * i}",
            "tls_ca": crypto / f"peerOrganizations/{dom}/peers/peer0.{dom}/tls/ca.crt",
            "admin_msp": crypto / f"peerOrganizations/{dom}/users/Admin@{dom}/msp",
            "chaincode_port": 9999 - i,
        }
    return orgs


def orderers() -> list:
    """Orderer nodes: [{name, address, ca}] (legacy: the single orderer on 127.0.0.1:7050)."""
    work = multiorg_work()
    if work is None:
        return [{"name": "orderer", "address": os.environ.get("FABRIC_ORDERER_ADDR", "127.0.0.1:7050"), "host_override": "orderer.example.com"}]
    _, o, _ = counts()
    out = []
    for j in range(o):
        host = "orderer" if j == 0 else f"orderer{j + 1}"
        out.append({"name": host, "address": f"localhost:{17050 if j == 0 else 7050 + 10 * j}", "host_override": None,
                    "ca": work / f"crypto/ordererOrganizations/example.com/orderers/{host}.example.com/tls/ca.crt"})
    return out


def pick_orderer() -> dict:
    """First orderer node that accepts connections (falls back to the first one, so the error stays meaningful)."""
    nodes = orderers()
    for n in nodes:
        if tcp_ok(n["address"].replace("localhost", "127.0.0.1")):
            return n
    return nodes[0]


def endorsers(orgs: dict, prefer: str = "") -> list:
    """The hospitals whose peers sign a write: K reachable ones (legacy: both A and B, as the old policy required).
    `prefer` (e.g. "Hospital B") is tried first so the submitting hospital endorses its own writes when it is up."""
    _, _, k = counts()
    names = list(orgs)
    if multiorg_work() is None:
        return names[:2]
    names.sort(key=lambda n: (n != prefer,))
    up = [n for n in names if tcp_ok(orgs[n]["address"])]
    chosen = up[:k]
    # fewer than K reachable: still send to K so the network gives the real, honest error
    return chosen if len(chosen) == k else (chosen + [n for n in names if n not in chosen])[:k]
