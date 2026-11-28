"""Package source only. Excludes local credentials, databases and dependency caches."""
from pathlib import Path
import hashlib
import zipfile

root = Path(__file__).resolve().parents[1]
target = root.parent / 'personal-asset-lifecycle-tracker-source.zip'
excluded = {'.git', '.venv', 'node_modules', 'dist', 'data', '__pycache__', '.pytest_cache'}
with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(root.rglob('*')):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(root)
        if excluded.intersection(relative.parts):
            continue
        if path.name.startswith('.env') and path.name != '.env.example':
            continue
        if path.suffix in ('.db', '.log', '.zip', '.bak'):
            continue
        archive.write(path, Path(root.name) / relative)
with zipfile.ZipFile(target) as archive:
    assert archive.testzip() is None
    print(f'{len(archive.namelist())} source files; {target.stat().st_size} bytes')
print('SHA256:', hashlib.sha256(target.read_bytes()).hexdigest())
