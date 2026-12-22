"""Package the reviewed skill files only. A local ledger never belongs here."""

import os
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "SKILL.md",
    "agents/openai.yaml",
    "references/coordination.md",
    "references/maintenance.md",
    "references/publication.md",
    "references/selection.md",
    "references/tracking.md",
    "references/verification.md",
    "scripts/preflight.py",
    "scripts/tracker.py",
)


def bundle(root, output):
    root = root.resolve()
    manifest = FILES + (("LICENSE",) if (root / "LICENSE").is_file() else ())
    contents = {}
    for name in manifest:
        path = root / name
        if not path.is_file() or path.is_symlink() or path.resolve() != path:
            raise ValueError(f"Invalid skill member: {name}")
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if not data.strip() or b"\0" in data:
            raise ValueError(f"Expected nonempty text: {name}")
        data.decode("utf-8")
        contents[f"rad-source/{name}"] = data

    output.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=output.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w") as archive:
            for name, data in contents.items():
                member = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                member.create_system = 3
                member.external_attr = 0o100644 << 16
                archive.writestr(member, data, compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(tmp) as archive:
            if archive.testzip() or archive.namelist() != list(contents):
                raise ValueError("Archive verification failed")
            for name, data in contents.items():
                if archive.read(name) != data:
                    raise ValueError(f"Unexpected bytes: {name}")
        os.replace(tmp, output)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return len(contents)


if __name__ == "__main__":
    total = bundle(ROOT, ROOT / "dist" / "rad-source.zip")
    print(f"Verified {total} files in dist/rad-source.zip")
