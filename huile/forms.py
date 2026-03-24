from django import forms
from .models import Huile

class HuileForm(forms.ModelForm):
    class Meta:
        model = Huile
        fields = ['vehicule', 'immatriculation', 'quantite_litre', 'motif']
        labels = {
            'vehicule': 'Véhicule / Modèle',
            'immatriculation': 'Immatriculation',
            'quantite_litre': 'Quantité (L)',
            'motif': 'Motif',
        }
        widgets = {
            'vehicule': forms.TextInput(attrs={'placeholder': 'Ex: Toyota Hilux'}),
            'immatriculation': forms.TextInput(attrs={'placeholder': 'Ex: LT-123-AB'}),
            'quantite_litre': forms.NumberInput(attrs={'step': '0.1', 'placeholder': 'Litres'}),
        }
