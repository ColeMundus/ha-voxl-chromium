import copy
import importlib
import os
import socketserver
import tempfile
import threading

import pytest

# Load the local package before the HA fixture isolates its config directory.
importlib.import_module("custom_components.voxl_chromium.client")

pytest_plugins = ["pytest_homeassistant_custom_component"]


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture(autouse=True, scope="module")
def reset_state_after_module(request, tmp_path_factory):
    env = dict(os.environ)
    # Only clean up temporary files created inside the module directory.
    previous = tempfile.tempdir
    scratch = tempfile.TemporaryDirectory(dir=tmp_path_factory.getbasetemp())
    tempfile.tempdir = scratch.name
    threads = {thread.ident for thread in threading.enumerate()}
    saved = {}
    for name, value in vars(request.module).items():
        if not name.startswith("__") and isinstance(value, (dict, list, set)):
            saved[name] = copy.deepcopy(value)
    try:
        yield
    finally:
        tempfile.tempdir = previous
        scratch.cleanup()
        os.environ.clear()
        os.environ.update(env)
    for name, value in saved.items():
        setattr(request.module, name, copy.deepcopy(value))
    for thread in list(threading.enumerate()):
        if thread.ident in threads or not thread.daemon or not thread.is_alive():
            continue
        target = getattr(thread, "_target", None)
        server = getattr(target, "__self__", None)
        if isinstance(server, socketserver.BaseServer):
            server.shutdown()
            server.server_close()
            thread.join(timeout=1)
