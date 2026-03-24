from django.db import models
from vehicules.models import Vehicule


class Intervention(models.Model):
    TYPE_CHOICES = [
        ('Reparation', 'Réparation'),
        ('Maintenance', 'Maintenance'),
        ('Carburant', 'Carburant'),
    ]

    vehicule = models.ForeignKey(Vehicule, on_delete=models.CASCADE, related_name='interventions')
    type_intervention = models.CharField(max_length=20, choices=TYPE_CHOICES)
    description = models.TextField()
    date_intervention = models.DateField()
    cout = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    def __str__(self):
        return f"{self.type_intervention} - {self.vehicule.immatriculation} - {self.date_intervention}"
