from django.http import HttpResponse
from django.db.models import Sum
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import A4

from .models import Carburant


def generer_rapport_carburant_pdf(request):
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="rapport_carburant.pdf"'

    doc = SimpleDocTemplate(response, pagesize=A4)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>RAPPORT CARBURANT</b>", styles['Title']))

    carburants = Carburant.objects.all()
    total = carburants.aggregate(total=Sum('quantite_litre'))['total'] or 0

    data = [['Type carburant', 'Quantité (L)', 'Date']]
    for c in carburants:
        data.append([
            c.type_carburant,
            f"{c.quantite_litre}",
            c.date_utilisation.strftime('%d/%m/%Y'),
        ])

    data.append(['TOTAL', f"{total} L", ''])

    table = Table(data)
    elements.append(table)

    doc.build(elements)
    return response
