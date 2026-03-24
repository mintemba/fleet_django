from django import forms
from .models import Carburant

class CarburantForm(forms.ModelForm):
    class Meta:
        model = Carburant
        fields = ['type_carburant', 'quantite_litre']
