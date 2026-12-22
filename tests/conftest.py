import os
import tempfile
from pathlib import Path

# Never touch the interactive workspace or use credentials during regression tests.
TEST_DIR = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["STUDIO_DATA"] = str(Path(TEST_DIR.name))
for name in ("STUDIO_API_KEY", "STUDIO_BASE_URL", "STUDIO_MODEL"):
    os.environ.pop(name, None)
os.environ["LANGSMITH_TRACING"] = "false"
