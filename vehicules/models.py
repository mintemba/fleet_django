from django.db import models

class Vehicule(models.Model):
    TYPE_CHOICES = [
        ('2R', 'Deux roues'),
        ('3R', 'Trois roues'),
        ('4R', 'Quatre roues'),
    ]

    immatriculation = models.CharField(max_length=50, unique=True)
    type_vehicule = models.CharField(max_length=2, choices=TYPE_CHOICES)
    marque = models.CharField(max_length=100)
    modele = models.CharField(max_length=100)
    annee = models.PositiveIntegerField()
    kilometrage = models.PositiveIntegerField(default=0)
    date_mise_service = models.DateField()
    actif = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.immatriculation} - {self.marque}"

