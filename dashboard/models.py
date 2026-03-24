from django.db import models
from django.utils import timezone

from vehicules.models import Vehicule


class Tracker(models.Model):
    name = models.CharField(max_length=100)
    vehicule = models.ForeignKey(Vehicule, on_delete=models.CASCADE, related_name='trackers')
    phone_label = models.CharField(max_length=120, blank=True)
    token = models.CharField(max_length=64, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.vehicule.immatriculation})"


class Position(models.Model):
    tracker = models.ForeignKey(Tracker, on_delete=models.CASCADE, related_name='positions')
    latitude = models.FloatField()
    longitude = models.FloatField()
    accuracy = models.FloatField(null=True, blank=True)
    speed = models.FloatField(null=True, blank=True)
    heading = models.FloatField(null=True, blank=True)
    recorded_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['tracker', '-recorded_at']),
        ]

    def __str__(self):
        return f"{self.tracker} @ {self.latitude},{self.longitude}"


class TrackingAccess(models.Model):
    allow_shared_view = models.BooleanField(default=False)
    share_token = models.CharField(max_length=64, unique=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return "Acces partage suivi"
