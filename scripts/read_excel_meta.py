from openpyxl import load_workbook
path = r"C:\Users\LENOVO\Desktop\EAGLEVISION\SUIVI DE CONSOMMATION DES HUILES A MOTEUR 2026 (1).xlsx"
wb = load_workbook(path, read_only=True, data_only=True)
print("SHEETS:", wb.sheetnames)
for sheet in wb.sheetnames:
    ws = wb[sheet]
    rows = list(ws.iter_rows(min_row=1, max_row=6, values_only=True))
    headers = rows[0] if rows else []
    print(f"\nSHEET: {sheet}")
    print("COLUMNS:", list(headers))
    print("SAMPLE:")
    for r in rows[1:4]:
        print(r)
