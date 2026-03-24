from django import forms

from .models import Intervention


class InterventionForm(forms.ModelForm):
    class Meta:
        model = Intervention
        fields = ['vehicule', 'type_intervention', 'description', 'date_intervention', 'cout']
        widgets = {
            'date_intervention': forms.DateInput(attrs={'type': 'date'}),
        }
