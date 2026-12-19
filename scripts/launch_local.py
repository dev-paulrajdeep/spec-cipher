"""Start the offline SpecCipher server and open its browser interface."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from socket import create_connection
from urllib.error import URLError
from urllib.request import urlopen

from speccipher.release.manifest import verify_release


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, default=Path("data/releases/CURRENT"))
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Choose a port between 1024 and 65535.")

    release_path = args.release.resolve()
    try:
        release_id = verify_release(release_path)["release_id"]
    except Exception as error:
        parser.error(f"Could not verify the release at {release_path}: {error}")
    address = f"http://127.0.0.1:{args.port}"
    env = {
        **os.environ,
        "SPEC_CIPHER_HOST": "127.0.0.1",
        "SPEC_CIPHER_PORT": str(args.port),
        "SPEC_CIPHER_RELEASE_PATH": str(release_path),
        "SPEC_CIPHER_EMBEDDING_DEVICE": args.device,
        "SPEC_CIPHER_HF_OFFLINE": "1",
        "HF_HUB_OFFLINE": "1",
        "HF_DEACTIVATE_ASYNC_LOAD": "1",
    }
    # Check the listening port before starting so an existing server cannot
    # satisfy the readiness check for this launch.
    try:
        with create_connection(("127.0.0.1", args.port), timeout=0.5):
            parser.error(f"Port {args.port} is already in use.")
    except OSError:
        pass

    with subprocess.Popen([sys.executable, "-m", "backend.app"], env=env) as server:
        try:
            deadline = time.monotonic() + 45
            while server.poll() is None and time.monotonic() < deadline:
                try:
                    with urlopen(f"{address}/health/ready", timeout=2) as response:
                        ready = json.load(response)
                    if ready.get("ready") and ready.get("release_id") == release_id:
                        break
                except (URLError, TimeoutError, ValueError):
                    pass
                time.sleep(0.25)
            else:
                print(f"SpecCipher could not start {release_id} at {address}.", file=sys.stderr)
                return 1
            print(f"SpecCipher is serving {release_id} at {address}.", flush=True)
            if not args.no_browser:
                webbrowser.open(address)
            return server.wait()
        except KeyboardInterrupt:
            return 0
        finally:
            if server.poll() is None:
                server.terminate()


if __name__ == "__main__":
    sys.exit(main())
