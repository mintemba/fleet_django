from django.contrib import admin

from .models import Tracker, Position, TrackingAccess


@admin.register(Tracker)
class TrackerAdmin(admin.ModelAdmin):
    list_display = ('name', 'vehicule', 'phone_label', 'is_active', 'created_at')
    search_fields = ('name', 'vehicule__immatriculation', 'phone_label', 'token')
    list_filter = ('is_active',)


@admin.register(Position)
class PositionAdmin(admin.ModelAdmin):
    list_display = ('tracker', 'latitude', 'longitude', 'recorded_at', 'created_at')
    search_fields = ('tracker__name', 'tracker__vehicule__immatriculation')
    list_filter = ('recorded_at',)


@admin.register(TrackingAccess)
class TrackingAccessAdmin(admin.ModelAdmin):
    list_display = ('allow_shared_view', 'share_token', 'updated_at')
