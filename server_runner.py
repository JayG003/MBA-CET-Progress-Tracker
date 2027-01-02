"""Controlled shutdown for the single-process local Waitress server."""

import signal

from time import monotonic


def run_server(app, *, port=8765):

    from waitress import create_server, wasyncore

    requested = app.extensions["shutdown_requested"]
    request_lock = app.extensions["request_lock"]

    socket_map = {}

    server = create_server(
        app,
        host="127.0.0.1",
        port=port,
        map=socket_map
    )

    keyboard_exit = False

    def handle_exit_signal(signum, frame):

        nonlocal keyboard_exit

        # Do not acquire locks or access the database
        # inside the signal handler.
        keyboard_exit = True

    handlers = {}

    try:
        signals = [signal.SIGINT]

        if hasattr(signal, "SIGBREAK"):
            signals.append(signal.SIGBREAK)

        for signum in signals:
            handlers[signum] = signal.signal(
                signum,
                handle_exit_signal
            )

        app.config["SHUTDOWN_AVAILABLE"] = True

        print(
            f"MBA CET Tracker: "
            f"http://127.0.0.1:{server.effective_port}",
            flush=True
        )

        def poll():
            wasyncore.loop(
                map=socket_map,
                timeout=0.1,
                count=1
            )

        while (
            not requested.is_set()
            and not keyboard_exit
        ):
            poll()

        requested.set()

        server.accepting = False

        # Wait for active application operations.
        # Continue servicing socket I/O while waiting.
        # No forced database-operation deadline.
        while not request_lock.acquire(
            blocking=False
        ):
            poll()

        request_lock.release()

        # Give the final HTTP response an opportunity
        # to reach the browser. This is not the
        # database safety mechanism.
        deadline = monotonic() + 0.5

        while (
            socket_map
            and monotonic() < deadline
        ):
            poll()

    finally:
        requested.set()

        app.config["SHUTDOWN_AVAILABLE"] = False

        # Also drain the active application request
        # if an unexpected server error occurs.
        with request_lock:
            pass

        try:
            server.task_dispatcher.shutdown()

        finally:
            try:
                server.close()

            finally:
                wasyncore.close_all(
                    map=socket_map,
                    ignore_all=True
                )

                for signum, previous in handlers.items():
                    signal.signal(
                        signum,
                        previous
                    )

    print(
        "MBA CET Tracker stopped safely.",
        flush=True
    )