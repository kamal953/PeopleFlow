from pathlib import Path

from dotenv import load_dotenv

# Load the repository-root .env for local development. Real environment
# variables (e.g. from systemd on EC2) take precedence and are never overridden.
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)
