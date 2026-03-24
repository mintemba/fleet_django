from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required, user_passes_test

from .forms import InterventionForm
from .models import Intervention


def _staff_only(user):
    return user.is_staff


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def ajouter_intervention(request):
    if request.method == "POST":
        form = InterventionForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('interventions:interventions_index')
    else:
        form = InterventionForm()

    return render(request, 'interventions/ajouter.html', {'form': form})


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def index(request):
    interventions = Intervention.objects.all()
    return render(request, 'interventions/index.html', {'interventions': interventions})


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def modifier_intervention(request, pk):
    intervention = get_object_or_404(Intervention, pk=pk)
    if request.method == "POST":
        form = InterventionForm(request.POST, instance=intervention)
        if form.is_valid():
            form.save()
            return redirect('interventions:interventions_index')
    else:
        form = InterventionForm(instance=intervention)
    return render(request, 'interventions/modifier.html', {'form': form, 'intervention': intervention})


@login_required
@user_passes_test(_staff_only, login_url='/login/')
@require_POST
def supprimer_intervention(request, pk):
    intervention = get_object_or_404(Intervention, pk=pk)
    intervention.delete()
    return redirect('interventions:interventions_index')
