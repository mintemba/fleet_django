from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import HttpResponse
from django.db.models import Sum
from django.utils.timezone import now
from django.conf import settings
from django.utils import timezone

from .forms import CarburantForm
from .models import Carburant
from .utils import generer_rapport_carburant_pdf


def _staff_only(user):
    return user.is_staff


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def carburant_list(request):
    carburants = Carburant.objects.all().order_by('-date_utilisation')
    return render(request, 'carburant/liste.html', {
        'carburants': carburants
    })


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def carburant_create(request):
    if request.method == 'POST':
        form = CarburantForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('carburant:carburant_list')
    else:
        form = CarburantForm()

    return render(request, 'carburant/ajouter.html', {
        'form': form
    })


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def carburant_update(request, pk):
    carburant = get_object_or_404(Carburant, pk=pk)
    if request.method == 'POST':
        form = CarburantForm(request.POST, instance=carburant)
        if form.is_valid():
            form.save()
            return redirect('carburant:carburant_list')
    else:
        form = CarburantForm(instance=carburant)
    return render(request, 'carburant/modifier.html', {'form': form, 'carburant': carburant})


@login_required
@user_passes_test(_staff_only, login_url='/login/')
@require_POST
def carburant_delete(request, pk):
    carburant = get_object_or_404(Carburant, pk=pk)
    carburant.delete()
    return redirect('carburant:carburant_list')


@login_required
@user_passes_test(_staff_only, login_url='/login/')
def rapport_carburant_pdf(request):
    response = generer_rapport_carburant_pdf(request)
    _log_export('carburant_pdf', request)
    return response


def _log_export(kind, request):
    try:
        log_path = settings.BASE_DIR / 'export_audit.log'
        line = f"{timezone.now().isoformat()} | {kind} | path={request.path} | params={dict(request.GET)}\n"
        with open(log_path, 'a', encoding='utf-8') as f:
            f.write(line)
    except Exception:
        pass
