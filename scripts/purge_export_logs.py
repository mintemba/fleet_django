from pathlib import Path

MAX_LINES = 10000
BASE_DIR = Path(__file__).resolve().parent.parent

def trim_file(path: Path):
    if not path.exists():
        return
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    if len(lines) > MAX_LINES:
        path.write_text("".join(lines[-MAX_LINES:]), encoding="utf-8")

def main():
    trim_file(BASE_DIR / "export_audit.log")
    trim_file(BASE_DIR / "export_purge.log")

if __name__ == "__main__":
    main()
