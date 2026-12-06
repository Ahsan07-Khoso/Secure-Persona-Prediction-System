"""
Encrypt files that were uploaded before encryption at rest was turned on.

Each file is decrypted-checked (SHA-256), encrypted with a new data key into a new file, and the
database row is switched over in a transaction; the old plaintext copy is then deleted.
"""
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from common import crypto
from common.keys import master_key
from files.models import ProtectedFile
from files.storage import StorageError, remove, resolve_inside, save_stream, sha256_of


class Command(BaseCommand):
    help = "Encrypt protected files that are still stored as plaintext."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="List the files that would be encrypted.")

    def handle(self, *args, dry_run=False, **options):
        root = settings.PROTECTED_FILES_ROOT
        pending = ProtectedFile.all_objects.filter(encryption="")
        done = skipped = 0
        for f in pending.iterator():
            try:
                path = resolve_inside(root, f.storage_path)
            except StorageError:
                skipped += 1
                continue
            if not path.exists() or sha256_of(path) != f.sha256:
                self.stderr.write(f"Skipped #{f.pk} {f.original_filename}: missing or checksum mismatch")
                skipped += 1
                continue
            if dry_run:
                self.stdout.write(f"Would encrypt #{f.pk} {f.original_filename}")
                continue
            key = crypto.new_data_key()
            with open(path, "rb") as fh:
                relative, secure_name, sha, _size = save_stream(root, iter(lambda: fh.read(65536), b""), f.extension, data_key=key)
            if sha != f.sha256:
                remove(root, relative)
                skipped += 1
                continue
            with transaction.atomic():
                ProtectedFile.all_objects.filter(pk=f.pk).update(
                    storage_path=relative, secure_filename=secure_name, encryption=crypto.ALGORITHM,
                    wrapped_key=crypto.wrap_key(master_key(), key, context=secure_name))
            remove(root, f.storage_path)
            done += 1
        self.stdout.write(self.style.SUCCESS(f"Encrypted {done} file(s); skipped {skipped}."))
