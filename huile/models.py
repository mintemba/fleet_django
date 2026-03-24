from django.db import models


class Huile(models.Model):
    vehicule = models.CharField(max_length=100)
    immatriculation = models.CharField(max_length=50, blank=True, default="")
    quantite_litre = models.FloatField()
    date = models.DateField(auto_now_add=True)
    motif = models.CharField(
        max_length=50,
        choices=[
            ('VIDANGE', 'Vidange'),
            ('COMPLEMENT', 'Complément'),
            ('REPARATION', 'Réparation'),
        ],
    )

    def __str__(self):
        immat = f" ({self.immatriculation})" if self.immatriculation else ""
        return f"{self.vehicule}{immat} - {self.quantite_litre} L"


class SuiviHuile(models.Model):
    month_label = models.CharField(max_length=30)
    immatriculation = models.CharField(max_length=50)
    vidange_reguliere = models.FloatField(null=True, blank=True)
    vidange_reparation = models.FloatField(null=True, blank=True)
    complement_niveau = models.FloatField(null=True, blank=True)
    qte_utilisee = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.month_label} - {self.immatriculation}"


class StockHuile(models.Model):
    month_label = models.CharField(max_length=30)
    qte_achetee = models.FloatField(null=True, blank=True)
    ancien_stock = models.FloatField(null=True, blank=True)
    nouveau_stock = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.month_label} - stock"
