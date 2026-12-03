"""T1's Locust launch (src/gates/t1_run.py run_locust), run for real against a local stub endpoint with a short
load shape. The gate runs one Locust process (LOCUST_PROCESSES = 1): on serverless the master/worker channel never
connected (6a8ed9e). The master/worker path stays for hosts where it works and is tested too."""
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from src.gates import t1_run


class Stub(BaseHTTPRequestHandler):
    # HTTP/1.1 keep-alive, as Model Serving speaks. On the HTTP/1.0 default the stub closed every connection after one
    # response, and locust's keep-alive client reusing a closed one read as failed samples (status 0, 10/26).
    protocol_version = "HTTP/1.1"

    def do_POST(self):  # noqa: N802
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        body = json.dumps({"predictions": [{"timing_ms": {"server_total": 5.0, "feature_lookup": 2.0}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def stub_server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def short_shape(monkeypatch, tmp_path):
    monkeypatch.setattr(t1_run, "WARMUP_S", 2)
    monkeypatch.setattr(t1_run, "MEASURE_S", 4)
    monkeypatch.setattr(t1_run, "WARM_USERS", 2)
    monkeypatch.setattr(t1_run, "USERS", 4)
    bodies = tmp_path / "bodies.jsonl"
    bodies.write_text("\n".join(json.dumps({"authorization_id": i}) for i in range(20)))
    out = tmp_path / "samples"
    out.mkdir()
    return bodies, out


def test_the_gate_runs_one_locust_process_without_the_worker_channel():
    main, workers = t1_run.locust_cmds("f.py")
    assert t1_run.LOCUST_PROCESSES == 1 and workers == []
    assert "--master" not in main and "--processes" not in main and "--headless" in main


@pytest.mark.timeout(180)
def test_single_process_returns_samples(tmp_path, monkeypatch):
    srv = stub_server()
    bodies, out = short_shape(monkeypatch, tmp_path)
    samples = t1_run.run_locust(f"http://127.0.0.1:{srv.server_address[1]}", "test-token", bodies, out, cpu={},
                                timeout_s=120)
    srv.shutdown()
    assert len(samples) > 0 and (samples[:, 2] == 1).all() and len(list(out.glob("samples-*.npy"))) == 1


@pytest.mark.timeout(180)
def test_master_and_workers_return_samples_from_every_worker(tmp_path, monkeypatch):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(t1_run, "WARMUP_S", 2)
    monkeypatch.setattr(t1_run, "MEASURE_S", 4)
    monkeypatch.setattr(t1_run, "WARM_USERS", 2)
    monkeypatch.setattr(t1_run, "USERS", 4)
    bodies = tmp_path / "bodies.jsonl"
    bodies.write_text("\n".join(json.dumps({"authorization_id": i}) for i in range(20)))
    out = tmp_path / "samples"
    out.mkdir()
    samples = t1_run.run_locust(f"http://127.0.0.1:{srv.server_address[1]}", "test-token", bodies, out, cpu={},
                                n_workers=2, timeout_s=120, port=free_port())
    srv.shutdown()
    assert len(samples) > 0 and (samples[:, 2] == 1).all()
    assert len(list(out.glob("samples-*.npy"))) == 2  # one file per worker, none from the master
