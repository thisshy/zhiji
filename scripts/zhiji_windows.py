"""Windows GUI entry point for the bundled distribution."""
import logging
from multiprocessing import freeze_support

if __name__ == "__main__":
    freeze_support()
    from backend.launcher import main

    try:
        main()
    except Exception:
        logging.exception("Unable to launch")
        raise
