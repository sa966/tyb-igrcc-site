"""infra/docker/app/entrypoint.sh: uvicorn trusts X-Forwarded-* only from
FORWARDED_ALLOW_IPS, defaulting to the container's Docker gateway (never "*",
since the app port is published on all host interfaces)."""

import re
import subprocess
from pathlib import Path

ENTRYPOINT = Path(__file__).resolve().parents[2] / "infra" / "docker" / "app" / "entrypoint.sh"


def _function(name: str) -> str:
    text = ENTRYPOINT.read_text()
    match = re.search(rf"^{name}\(\) \{{.*?^\}}", text, re.S | re.M)
    assert match, f"{name} not found"
    return match.group(0)


def test_detect_gateway_parses_proc_net_route(tmp_path):
    route = tmp_path / "route"
    route.write_text(
        "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"
        "eth0\t000012AC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0\n"
        "eth0\t00000000\t010012AC\t0003\t0\t0\t0\t00000000\t0\t0\t0\n"
    )
    out = subprocess.run(
        ["bash", "-c", f"{_function('detect_gateway')}\ndetect_gateway {route}"],
        capture_output=True, text=True, check=True,
    )
    assert out.stdout.strip() == "172.18.0.1"


def test_every_uvicorn_start_passes_proxy_headers_and_never_trusts_star():
    text = ENTRYPOINT.read_text()
    starts = [m.start() for m in re.finditer(r"exec uvicorn ", text)]
    assert len(starts) == 3
    for start in starts:
        command = text[start:text.index("\nelif", start) if "\nelif" in text[start:] else len(text)]
        command = command.split("\nelse")[0].split("\nfi")[0]
        assert '"${PROXY_ARGS[@]}"' in command
    assert 'PROXY_ARGS=(--proxy-headers --forwarded-allow-ips "$FORWARDED_ALLOW_IPS")' in text
    assert 'FORWARDED_ALLOW_IPS="${FORWARDED_ALLOW_IPS:-127.0.0.1}"' in text
    assert 'FORWARDED_ALLOW_IPS="*"' not in text and "FORWARDED_ALLOW_IPS:-*" not in text
