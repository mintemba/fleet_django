from django import forms
from .models import Vehicule

class VehiculeForm(forms.ModelForm):
    class Meta:
        model = Vehicule
        fields = ['immatriculation', 'type_vehicule', 'marque', 'modele', 'annee', 'kilometrage', 'date_mise_service', 'actif']
        widgets = {
            'date_mise_service': forms.DateInput(attrs={'type': 'date'}),
        }
