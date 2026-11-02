"""Bounded XLSX cost parsing. No formulas, macros, external links or URL fetches."""
import base64
import binascii
import csv
import io
from zipfile import ZipFile,BadZipFile
from openpyxl import load_workbook


def xlsx_costs_to_csv(encoded,sheet_name=''):
    if not isinstance(encoded,str) or len(encoded)>7_000_000:raise ValueError('Excel upload exceeds limit')
    try:data=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error) as exc:raise ValueError('Invalid base64 workbook') from exc
    if len(data)>5_000_000:raise ValueError('Workbook exceeds 5 MB')
    try:
        with ZipFile(io.BytesIO(data)) as z:
            entries=z.infolist()
            if len(entries)>2000 or sum(i.file_size for i in entries)>32_000_000:raise ValueError('Workbook expanded size exceeds limit')
            if any(i.file_size>max(1,i.compress_size)*1000 for i in entries):raise ValueError('Workbook compression ratio exceeds limit')
            if any('vbaproject' in i.filename.lower() or 'externallinks/' in i.filename.lower() or 'embeddings/' in i.filename.lower() for i in entries):raise ValueError('Macros, embedded files and external links are not supported')
            for entry in entries:
                if entry.filename.lower().endswith('.xml'):
                    content=z.read(entry).upper()
                    if b'<!DOCTYPE' in content or b'<!ENTITY' in content:raise ValueError('XML entity declarations are not supported')
        workbook=load_workbook(io.BytesIO(data),read_only=True,data_only=False,keep_links=False)
    except (BadZipFile,KeyError,OSError,TypeError) as exc:raise ValueError('Invalid XLSX workbook') from exc
    try:
        if not sheet_name:
            if len(workbook.sheetnames)!=1:raise ValueError('Choose the worksheet when multiple sheets exist')
            sheet_name=workbook.sheetnames[0]
        if sheet_name not in workbook.sheetnames:raise ValueError('Worksheet not found')
        sheet=workbook[sheet_name]
        if sheet.max_row>10001 or sheet.max_column>30:raise ValueError('Worksheet exceeds 10,000 rows or 30 columns')
        output=io.StringIO();writer=csv.writer(output)
        for number,row in enumerate(sheet.iter_rows(),1):
            if number>10001:raise ValueError('Too many rows')
            if any(c.data_type=='f' for c in row):raise ValueError('Formula cells are not allowed in cost imports')
            values=[c.value for c in row]
            while values and values[-1] is None:values.pop()
            if not values:continue
            writer.writerow(['' if v is None else str(v) for v in values])
        return output.getvalue()
    finally:workbook.close()
