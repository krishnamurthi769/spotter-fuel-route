import csv
import gzip

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from trips.models import Place, Station

DATA = settings.BASE_DIR / "data"


class Command(BaseCommand):
    help = "Load the prepared places and stations into the database. Safe to run again."

    @transaction.atomic
    def handle(self, *args, **options):
        with gzip.open(DATA / "places.csv.gz", "rt", encoding="utf-8") as f:
            self.replace(Place, csv.DictReader(f))
        with open(DATA / "stations.csv", encoding="utf-8") as f:
            self.replace(Station, csv.DictReader(f))

    def replace(self, model, rows):
        model.objects.all().delete()
        model.objects.bulk_create((model(**row) for row in rows), batch_size=5000)
        self.stdout.write(f"Loaded {model.objects.count()} {model._meta.verbose_name_plural}")
