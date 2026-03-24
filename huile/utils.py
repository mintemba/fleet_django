from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from django.http import HttpResponse
from django.utils.timezone import now
from django.db.models import Sum

from .models import Huile


def generer_rapport_huile_pdf(request):
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="rapport_huile.pdf"'

    p = canvas.Canvas(response, pagesize=A4)
    width, height = A4

    p.setFont("Helvetica-Bold", 14)
    p.drawString(50, height - 50, "RAPPORT DE CONSOMMATION D’HUILE MOTEUR")

    p.setFont("Helvetica", 10)
    p.drawString(50, height - 80, f"Date : {now().strftime('%d/%m/%Y')}")

    y = height - 120

    rapports = (
        Huile.objects
        .values('vehicule')
        .annotate(total=Sum('quantite_litre'))
        .order_by('vehicule')
    )

    for r in rapports:
        p.drawString(
            50, y,
            f"Véhicule : {r['vehicule']} | Total : {r['total']} L"
        )
        y -= 20

        if y < 50:
            p.showPage()
            y = height - 50

    p.showPage()
    p.save()

    return response
