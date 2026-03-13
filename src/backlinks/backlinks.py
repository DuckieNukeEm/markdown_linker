import backlinks.io as io
import backlinks.markdown as md
import backlinks.path as path
from backlinks.logging import logging

if __name__ == "__main__":
    logging.setup_logging()
    logger = logging.getLogger(__name__)  # Get logger for main module
