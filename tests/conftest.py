"""Reset process state after each test module.

Order is randomized. A module must not leave environment variables, mutated
globals, socket servers, or temp directories for the next file.
"""

import copy
import os
import socketserver
import sys
import tempfile
import threading

import pytest


def _snapshot(module):
    saved = {}
    for name, value in vars(module).items():
        if name.startswith("__"):
            continue
        if isinstance(value, (dict, list, set)):
            saved[name] = copy.deepcopy(value)
    return saved


def _restore(module, saved):
    for name, value in saved.items():
        setattr(module, name, copy.deepcopy(value))


def _proxy_snapshot():
    proxy = sys.modules.get("ingress_proxy")
    if proxy is None:
        return None
    return (
        copy.deepcopy(proxy.STATE),
        copy.deepcopy(proxy.NAVIGATION),
        copy.deepcopy(dict(proxy.INPUT_STATE)),
    )


def _proxy_restore(saved):
    if saved is None:
        return
    proxy = sys.modules.get("ingress_proxy")
    if proxy is None:
        return
    state, navigation, inputs = saved
    proxy.STATE.clear()
    proxy.STATE.update(state)
    proxy.NAVIGATION.clear()
    proxy.NAVIGATION.update(navigation)
    proxy.INPUT_STATE.clear()
    proxy.INPUT_STATE.update(inputs)


def _stop_new_servers(already):
    for thread in list(threading.enumerate()):
        if thread.ident in already or not thread.daemon or not thread.is_alive():
            continue
        target = getattr(thread, "_target", None)
        server = getattr(target, "__self__", None)
        if not isinstance(server, socketserver.BaseServer):
            continue
        server.shutdown()
        server.server_close()
        thread.join(timeout=1)


@pytest.fixture(autouse=True, scope="module")
def reset_state_after_module(request, tmp_path_factory):
    env = dict(os.environ)
    # Only clean up temporary files created inside the module directory.
    previous = tempfile.tempdir
    scratch = tempfile.TemporaryDirectory(dir=tmp_path_factory.getbasetemp())
    tempfile.tempdir = scratch.name
    threads = {thread.ident for thread in threading.enumerate()}
    saved = _snapshot(request.module)
    proxy = _proxy_snapshot()
    try:
        yield
    finally:
        tempfile.tempdir = previous
        scratch.cleanup()
        os.environ.clear()
        os.environ.update(env)
    _restore(request.module, saved)
    _proxy_restore(proxy)
    _stop_new_servers(threads)
