import os, sys, time, subprocess, pathlib, signal, httpx, datetime

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "logs"
DATA_DIR.mkdir(parents=True, exist_ok=True)

_proc = None
_current = {
    "model_path": None,
    "host": "127.0.0.1",
    "port": 8082,
}

def _log_file():
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    return DATA_DIR / f"llama-{ts}.log"

def stop_server():
    global _proc, _current
    if _proc and _proc.poll() is None:
        try:
            # ask nicely
            _proc.terminate()
            _proc.wait(timeout=8)
        except Exception:
            try:
                _proc.kill()
            except Exception:
                pass
    _proc = None
    _current["model_path"] = None

def start_server(model_path:str, host:str="127.0.0.1", port:int=8082,
                 n_ctx:int=4096, n_threads:int=8, n_gpu_layers:int=0) -> dict:
    """
    Launch llama_cpp.server in *this venv* using the provided GGUF path.
    Writes stdout/stderr to data/logs/llama-YYYYMMDD-HHMMSS.log
    """
    global _proc, _current
    stop_server()

    model_path = str(pathlib.Path(model_path).resolve())
    python = sys.executable
    args = [
        python, "-m", "llama_cpp.server",
        "--model", model_path,
        "--host", host, "--port", str(port),
        "--n_ctx", str(n_ctx),
        "--n_threads", str(n_threads),
        "--n_gpu_layers", str(n_gpu_layers),
    ]
    lf = open(_log_file(), "a", encoding="utf-8", buffering=1)
    creationflags = 0x00000008  # CREATE_NEW_CONSOLE (Windows safe)
    try:
        _proc = subprocess.Popen(
            args,
            stdout=lf, stderr=subprocess.STDOUT,
            creationflags=creationflags if os.name == "nt" else 0
        )
    except Exception as e:
        lf.write(f"\n[error] failed to start: {e}\n")
        lf.close()
        raise

    # wait until /v1/models responds (max ~30s)
    base = f"http://{host}:{port}"
    ok = False
    for _ in range(60):
        if _proc.poll() is not None:
            break
        try:
            r = httpx.get(f"{base}/v1/models", timeout=0.5)
            if r.status_code == 200:
                ok = True
                break
        except Exception:
            pass
        time.sleep(0.5)

    _current.update({"model_path": model_path, "host": host, "port": port})
    return {"ok": ok, "pid": _proc.pid if _proc else None, **_current}

def status() -> dict:
    global _proc
    return {
        "running": bool(_proc and _proc.poll() is None),
        "pid": (_proc.pid if _proc else None),
        **_current
    }
