"""Print a new random 256-bit master key for FILE_ENCRYPTION_KEY."""
from django.core.management.base import BaseCommand

from common.crypto import generate_master_key


class Command(BaseCommand):
    help = "Generate a new FILE_ENCRYPTION_KEY (32 random bytes, base64). Put it in .env and keep it secret."

    def handle(self, *args, **options):
        self.stdout.write(f"FILE_ENCRYPTION_KEY={generate_master_key()}")
        self.stderr.write(self.style.WARNING(
            "Back this key up safely. Losing it means encrypted files can never be read again; "
            "changing it requires re-wrapping the file keys."))
