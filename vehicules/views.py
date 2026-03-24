from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required, user_passes_test
from .models import Vehicule
from .forms import VehiculeForm


def _staff_only(user):
    return user.is_staff


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def liste_vehicules(request):
    # Récupérer tous les véhicules
    vehicules = Vehicule.objects.all()

    # Statistiques
    total_vehicules = vehicules.count()
    total_interventions = sum([v.interventions.count() for v in vehicules])
    vehicules_en_maintenance = sum([1 for v in vehicules if v.interventions.filter(type_intervention='Maintenance').exists()])
    vehicules_risque = [v for v in vehicules if v.kilometrage > 100000]  # exemple alerte kilométrage

    context = {
        'vehicules': vehicules,
        'total_vehicules': total_vehicules,
        'total_interventions': total_interventions,
        'vehicules_en_maintenance': vehicules_en_maintenance,
        'vehicules_risque': vehicules_risque,
    }

    return render(request, 'vehicules/liste.html', context)


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def ajouter_vehicule(request):
    if request.method == 'POST':
        form = VehiculeForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('vehicules:liste_vehicules')  # Redirige vers le tableau de bord
    else:
        form = VehiculeForm()
    return render(request, 'vehicules/ajouter.html', {'form': form})


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def modifier_vehicule(request, pk):
    vehicule = get_object_or_404(Vehicule, pk=pk)
    if request.method == 'POST':
        form = VehiculeForm(request.POST, instance=vehicule)
        if form.is_valid():
            form.save()
            return redirect('vehicules:liste_vehicules')
    else:
        form = VehiculeForm(instance=vehicule)
    return render(request, 'vehicules/modifier.html', {'form': form, 'vehicule': vehicule})


@login_required
@user_passes_test(_staff_only, login_url='/login/')
@require_POST
def supprimer_vehicule(request, pk):
    vehicule = get_object_or_404(Vehicule, pk=pk)
    vehicule.delete()
    return redirect('vehicules:liste_vehicules')
