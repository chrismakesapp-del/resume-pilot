"""Identify and purge orphaned storage objects not referenced by active file_assets records."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "api"))

from sqlalchemy import select  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.models import FileAsset  # noqa: E402
from app.storage.factory import get_storage_provider  # noqa: E402


def cleanup_orphaned_objects(dry_run: bool = True) -> list[str]:
    storage = get_storage_provider()
    db = SessionLocal()
    try:
        active_keys = set(
            db.execute(
                select(FileAsset.object_key).where(FileAsset.is_deleted.is_(False))
            ).scalars().all()
        )
        all_stored = storage.list_keys("accounts/")
        orphans = [k for k in all_stored if k not in active_keys]
        if not dry_run:
            for key in orphans:
                storage.delete_object(key)
        return orphans
    finally:
        db.close()


if __name__ == "__main__":
    execute = "--delete" in sys.argv
    found = cleanup_orphaned_objects(dry_run=not execute)
    mode = "DELETED" if execute else "DRY-RUN (pass --delete to purge)"
    print(f"[{mode}] Found {len(found)} orphaned storage object(s).")
    for k in found:
        print(f"  - {k}")
