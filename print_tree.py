from __future__ import annotations

from pathlib import Path


# Directories/files that should NOT appear in the project tree.
IGNORED_NAMES = {
    # Git
    ".git",

    # Python environments
    ".venv",
    "venv",
    "env",

    # Python caches
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".pyright",
    ".tox",

    # Node / frontend generated files
    "node_modules",
    ".next",
    "dist",
    "build",

    # IDE/editor files
    ".idea",
    ".vscode",

    # Other generated/cache directories
    ".cache",
    ".coverage",
}

IGNORED_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".log",
}


def should_ignore(path: Path) -> bool:
    """Return True if a file or directory should be hidden."""
    if path.name in IGNORED_NAMES:
        return True

    if path.is_file() and path.suffix in IGNORED_SUFFIXES:
        return True

    return False


def print_tree(
    directory: Path,
    prefix: str = "",
) -> None:
    """Recursively print a clean project tree."""
    entries = [
        entry
        for entry in directory.iterdir()
        if not should_ignore(entry)
    ]

    entries.sort(
        key=lambda path: (
            not path.is_dir(),
            path.name.lower(),
        )
    )

    for index, entry in enumerate(entries):
        is_last = index == len(entries) - 1

        connector = "└── " if is_last else "├── "

        print(f"{prefix}{connector}{entry.name}")

        if entry.is_dir():
            extension = "    " if is_last else "│   "
            print_tree(
                entry,
                prefix + extension,
            )


def main() -> None:
    """Print the project tree from the current script location."""
    root = Path(__file__).resolve().parent

    print(root.name)
    print_tree(root)


if __name__ == "__main__":
    main()