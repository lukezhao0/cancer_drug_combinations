from pathlib import Path
from sheldon.core.io import load_dotenv

def main():
    load_dotenv(Path.cwd() / ".env")
    import os
    os.environ.setdefault("SHELDON_RUNS", str(Path.cwd() / "runs"))  # else runs land in site-packages
    import combo_agent.benchmark  # noqa: F401  registers combo-mechanism
    import combo_agent.mechanism  # noqa: F401  M1 mechanism tasks without callable tools
    import combo_agent.heldout    # noqa: F401  registers combo-heldout (outcome-scored)
    from sheldon.cli import main as sheldon_main
    return sheldon_main()

if __name__ == "__main__":
    raise SystemExit(main())