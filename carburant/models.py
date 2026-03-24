from django.db import models

class Carburant(models.Model):
    type_carburant = models.CharField(max_length=50)
    quantite_litre = models.FloatField()
    date_utilisation = models.DateField(auto_now_add=True)

    def __str__(self):
        return f"{self.type_carburant} - {self.quantite_litre}L"
