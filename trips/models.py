from django.db import models


class Place(models.Model):
    """A US town, used to turn "Dallas, TX" into coordinates without a web call."""

    key = models.CharField(max_length=120)  # normalised name, see services/names.py
    state = models.CharField(max_length=2)
    latitude = models.FloatField()
    longitude = models.FloatField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["key", "state"], name="unique_place")]


class Station(models.Model):
    """A US truck stop with its lowest listed price and its town's coordinates."""

    opis_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=200)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2)
    price = models.FloatField(help_text="US dollars per gallon")
    latitude = models.FloatField()
    longitude = models.FloatField()

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state})"
