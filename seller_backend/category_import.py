"""Category insights import (BotsTeam 2.0, Phase 3).

User-supplied Category Insights data in PDF, CSV or XLSX form is parsed
into provenance-labelled datasets. Nothing here calls Amazon, nothing
estimates a missing number, and nothing is presented as live: every
dataset carries never_live=True, and every value carries a confidence
label saying exactly how it was read.

Confidence vocabulary (a value is only as good as its label):
- exact: digits as printed, no rounding, no extraction artifact.
- display_rounded: the source itself prints a rounded magnitude
  (21.5K, 37.3M) — the digits are Amazon's display, never an exact count.
- display_rounded_extraction_split: the print's text layer splits the
  leading digit (pypdf reads "3 7.3 M" where the page shows 37.3M).
  The value is re-joined from the split tokens and flagged, never
  silently treated as exact.
- threshold: a lower bound only (">1000"), never a count.
- ambiguous_series: the print's legend lists two series (Search Volume
  and Click Count) but the numbers cannot be told apart — the keyword
  figures are one of the two, and the output says so.
- labels_only: a label with no value in the source (star-rating buckets).
- no_data: the source itself reports no data for the metric.
- unparseable: the cell could not be read as a number; kept, flagged,
  never dropped silently and never zero-filled.

Persistence decision (Phase 3 scope): import means parse + validate +
compare. Datasets are returned to the caller and round-trip through
serialize/deserialize with provenance intact; they are NOT stored in a
new table. Saved-shortlist storage is a Phase 6 dashboard decision,
not smuggled into this phase.
"""

import base64
import binascii
import csv
import io
import json
import re
from decimal import Decimal, InvalidOperation

PARSER_VERSION = 'category-import-1'
MAX_PDF_BYTES = 5_000_000
MAX_PDF_PAGES = 20
MAX_CSV_CHARS = 1_000_000
MAX_CSV_ROWS = 10_001
MAX_SOURCES = 5

_CSV_REQUIRED = ('category', 'marketplace', 'metric_label', 'value_display')
_CSV_OPTIONAL = ('metric_section', 'note')


def _norm_header(field):
    return re.sub(r'[\s_\-]+', '', field.strip().lower())


def _fail(code):
    raise ValueError(code)


def parse_value_display(raw):
    """Parse one displayed value into (numeric str|None, unit|None, confidence, note)."""
    s = (raw or '').strip() if isinstance(raw, str) else ''
    if s == '' or s.lower() in ('no data present', 'n/a', 'na', '-', 'none'):
        return {'value_display': s or None, 'value_numeric': None, 'unit': None,
                'confidence': 'no_data', 'note': 'source reports no data or blank'}
    if s.startswith('>'):
        inner = parse_value_display(s[1:].strip())
        if inner['value_numeric'] is None:
            return {'value_display': s, 'value_numeric': None, 'unit': None,
                    'confidence': 'unparseable', 'note': 'threshold value could not be read'}
        return {'value_display': s, 'value_numeric': inner['value_numeric'],
                'unit': inner['unit'], 'confidence': 'threshold',
                'note': 'lower bound only, never a count'}
    split = re.fullmatch(r'(\d)\s+(\d[\d,]*\.\d+)\s*([KM])', s)
    if split:
        joined = split.group(1) + split.group(2)
        try:
            number = Decimal(joined.replace(',', ''))
        except InvalidOperation:
            return {'value_display': s, 'value_numeric': None, 'unit': None,
                    'confidence': 'unparseable', 'note': 'split magnitude could not be read'}
        scale = Decimal(1000) if split.group(3) == 'K' else Decimal(1000000)
        return {'value_display': joined + split.group(3),
                'value_numeric': format((number * scale).normalize(), 'f'), 'unit': None,
                'confidence': 'display_rounded_extraction_split',
                'note': 'raw text split the leading digit; re-joined from split tokens, display-rounded'}
    match = re.fullmatch(r'([\d,]+(?:\.\d+)?)\s*([%‰])', s)
    if match:
        return {'value_display': s, 'value_numeric': match.group(1).replace(',', ''),
                'unit': match.group(2), 'confidence': 'exact', 'note': ''}
    match = re.fullmatch(r'\$\s*([\d,]+(?:\.\d+)?)', s)
    if match:
        return {'value_display': s, 'value_numeric': match.group(1).replace(',', ''),
                'unit': '$', 'confidence': 'exact',
                'note': 'currency symbol as printed; marketplace currency not assumed'}
    match = re.fullmatch(r'([\d,]+(?:\.\d+)?)\s*([KM])', s)
    if match:
        try:
            number = Decimal(match.group(1).replace(',', ''))
        except InvalidOperation:
            return {'value_display': s, 'value_numeric': None, 'unit': None,
                    'confidence': 'unparseable', 'note': 'rounded magnitude could not be read'}
        scale = Decimal(1000) if match.group(2) == 'K' else Decimal(1000000)
        return {'value_display': s, 'value_numeric': format((number * scale).normalize(), 'f'),
                'unit': None, 'confidence': 'display_rounded',
                'note': 'source prints a rounded magnitude, never an exact count'}
    match = re.fullmatch(r'[\d,]+(?:\.\d+)?', s)
    if match:
        return {'value_display': s, 'value_numeric': s.replace(',', ''),
                'unit': None, 'confidence': 'exact', 'note': ''}
    return {'value_display': s, 'value_numeric': None, 'unit': None,
            'confidence': 'unparseable', 'note': 'value could not be read as a number'}


def _metric(section, label, raw, note=''):
    parsed = parse_value_display(raw)
    if note:
        parsed['note'] = (parsed['note'] + '; ' + note).strip('; ')
    return {'section': section, 'label': label, **parsed}


def _dataset(source_type, source_name, context, metrics, sections_without_values, warnings):
    return {'source': {'source_type': source_type, 'source_name': source_name,
                       'parser_version': PARSER_VERSION},
            'context': context,
            'metrics': metrics,
            'sections_without_values': sections_without_values,
            'warnings': warnings,
            'never_live': True}


def parse_category_insights_csv(text, source_name='pasted-csv'):
    """Parse CSV rows into one dataset per (category, marketplace) pair.

    Required columns (normalised, case/punctuation-insensitive):
    category, marketplace, metric_label, value_display.
    Optional: metric_section (default 'imported'), note.
    A row with an unparseable value is kept and flagged, never dropped;
    a row missing category, marketplace or label is skipped with a warning.
    """
    if not isinstance(text, str) or len(text) > MAX_CSV_CHARS:
        _fail('csv_size_limit')
    reader = csv.reader(io.StringIO(text, newline=''), strict=True)
    try:
        header = next(reader)
    except (StopIteration, csv.Error):
        _fail('csv_header_missing')
    if not header or len(header) > 10:
        _fail('csv_header_invalid')
    columns = {}
    for field in header:
        key = _norm_header(field)
        if key in ('category', 'marketplace', 'metriclabel', 'valuedisplay',
                   'metricsection', 'note'):
            canonical = {'metriclabel': 'metric_label', 'valuedisplay': 'value_display',
                         'metricsection': 'metric_section'}.get(key, key)
            if canonical in columns:
                _fail('csv_duplicate_column')
            columns[canonical] = field
    if not set(_CSV_REQUIRED) <= set(columns):
        _fail('csv_missing_columns')
    grouped = {}
    order = []
    warnings = []
    rows = 0
    try:
        for values in reader:
            if not values:
                continue
            if len(values) != len(header):
                _fail('csv_row_width')
            rows += 1
            if rows > MAX_CSV_ROWS:
                _fail('csv_row_limit')
            row = dict(zip(header, values))
            get = lambda name: row.get(columns[name], '').strip() if name in columns else ''
            category, marketplace, label = get('category'), get('marketplace'), get('metric_label')
            if not category or not marketplace or not label:
                warnings.append('row skipped: missing category, marketplace or metric_label')
                continue
            key = (category, marketplace)
            if key not in grouped:
                grouped[key] = []
                order.append(key)
            section = get('metric_section') or 'imported'
            metric = _metric(section, label, get('value_display'), get('note'))
            if any(m['section'] == section and m['label'] == label for m in grouped[key]):
                warnings.append('duplicate metric %s/%s kept first, later row ignored' % (section, label))
                continue
            if metric['confidence'] == 'unparseable':
                warnings.append('unparseable value kept and flagged for %s/%s' % (section, label))
            grouped[key].append(metric)
    except csv.Error:
        _fail('csv_invalid')
    datasets = []
    for category, marketplace in order:
        datasets.append(_dataset('csv', source_name,
                                 {'category': category, 'marketplace': marketplace,
                                  'product_type': None, 'item_type': None, 'window': None,
                                  'print_date_raw': None, 'context_source': 'row_context'},
                                 grouped[(category, marketplace)], [], warnings))
    return datasets


def _clean_lines(text):
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        # Strip leading icon/private-use glyphs the print embeds before
        # section headers (e.g. before "Return Ratio"); '>' and '$' are
        # kept because they carry value meaning (thresholds, money).
        line = re.sub(r'^[^\w>$]+', '', line)
        if not line or not re.search(r'[A-Za-z0-9]', line):
            continue
        lines.append(line)
    return lines


def extract_pdf_metrics(text):
    """Extract context + metrics from Seller Central Category Insights print text.

    Only the sections below are extracted; anything else (feature bars,
    price bands, room lists) is labels-only and reported as not extracted.
    The selected time window is not visible in the print, so window is
    always None with a warning — never inferred from the listed options.
    """
    lines = _clean_lines(text)
    joined = '\n'.join(lines)
    context = {'category': None, 'marketplace': None, 'product_type': None,
               'item_type': None, 'window': None, 'print_date_raw': None,
               'context_source': 'extracted'}
    warnings = []
    match = re.search(r'Display Insight for the Category (.+?) in (.+?)$', joined, re.MULTILINE)
    if match:
        context['category'], context['marketplace'] = match.group(1).strip(), match.group(2).strip()
    else:
        warnings.append('category/marketplace header not found in print')
        context['context_source'] = 'partial'
    match = re.search(r'^(.+?): Performance\b', joined, re.MULTILINE)
    if match:
        context['item_type'] = match.group(1).strip()
    footer = re.search(r'(\d{2}/\d{2}/\d{4}, \d{2}:\d{2})', joined)
    if footer:
        context['print_date_raw'] = footer.group(1)
        context['print_date_note'] = 'footer timestamp as printed; day/month order not asserted'
    warnings.append('selected time window not visible in print; window left unknown, never inferred')
    metrics = []

    def after(header):
        try:
            return lines.index(header) + 1
        except ValueError:
            return None

    idx = after('Most Popular Keywords')
    if idx is not None:
        # Skip the subtitle line between the header and the first figure.
        skipped = 0
        while idx < len(lines) and not re.fullmatch(r'([\d,]+)\s+(.+)', lines[idx]) \
                and skipped < 10:
            idx += 1
            skipped += 1
        while idx < len(lines):
            kw = re.fullmatch(r'([\d,]+)\s+(.+)', lines[idx])
            if not kw:
                break
            metrics.append(_metric('keywords', kw.group(2), kw.group(1),
                                   'Search Volume vs Click Count indistinguishable in print; legend lists both'))
            metrics[-1]['confidence'] = 'ambiguous_series'
            idx += 1
    idx = after('Search to purchase ratio')
    if idx is not None:
        for line in lines[idx:idx + 6]:
            split = re.fullmatch(r'(\d)\s*\.(\d+)‰', line)
            if split:
                metric = _metric('demand', 'Search to purchase ratio',
                                 split.group(1) + '.' + split.group(2) + '‰')
                if ' ' in line:
                    metric['confidence'] = 'display_rounded_extraction_split'
                    metric['note'] = 'raw text split the leading digit; re-joined, flagged'
                metrics.append(metric)
            avg = re.fullmatch(r'([\d.]+)‰ product type average', line)
            if avg:
                metrics.append(_metric('demand', 'Search to purchase ratio (product type average)',
                                       avg.group(1) + '‰'))
    idx = after('Return Ratio')
    if idx is not None:
        for line in lines[idx:idx + 6]:
            plain = re.fullmatch(r'([\d.]+)%', line)
            if plain:
                metrics.append(_metric('returns', 'Return Ratio', plain.group(1) + '%'))
            avg = re.fullmatch(r'([\d.]+)% product type average', line)
            if avg:
                metrics.append(_metric('returns', 'Return Ratio (product type average)',
                                       avg.group(1) + '%'))
    idx = after('Reasons for returns')
    if idx is not None:
        while idx < len(lines):
            reason = re.fullmatch(r'(\d+)%\s+(.+)', lines[idx])
            if not reason:
                break
            metrics.append(_metric('return_reasons', reason.group(2), reason.group(1) + '%'))
            idx += 1
    offer_labels = ('Number of sellers', 'Number of new brands', 'Number of ASINs',
                    'Number of new ASINs')
    for pos, line in enumerate(lines):
        if line in offer_labels and pos + 1 < len(lines):
            metrics.append(_metric('offer_selection', line, lines[pos + 1]))
    idx = after('Offers per ASIN')
    if idx is not None and idx < len(lines) and re.fullmatch(r'[\d,]+', lines[idx]):
        metrics.append(_metric('offer_selection', 'Offers per ASIN', lines[idx]))
    idx = after('Star Ratings')
    if idx is not None:
        while idx < len(lines) and lines[idx] in ('4+', '3', '2', '1'):
            metrics.append({'section': 'star_ratings', 'label': lines[idx],
                            'value_display': None, 'value_numeric': None, 'unit': None,
                            'confidence': 'labels_only',
                            'note': 'rating buckets without counts in print'})
            idx += 1
    for line in lines:
        spend = re.fullmatch(r'Average daily Ad spend is \$([\d.]+)', line)
        if spend:
            metrics.append(_metric('advertising', 'Average daily Ad spend', '$' + spend.group(1)))
        majority = re.fullmatch(r'Majority spend upto \$([\d.]+)', line)
        if majority:
            metrics.append(_metric('advertising', 'Majority spend up to', '$' + majority.group(1)))
    idx = after('Conversion Rate per Price Range')
    if idx is not None and idx < len(lines) and lines[idx].lower() == 'no data present':
        metrics.append(_metric('conversion', 'Conversion Rate per Price Range', 'No data Present'))
    sections_without_values = []
    for header in ('Units Sold', 'Net Sales', 'Search Performance', 'Glance Views'):
        if header in lines:
            sections_without_values.append(header + ': trend chart only, no extractable values')
    if 'Favorite Features' in joined or 'Area Rugs: Features' in joined:
        warnings.append('feature bars and price bands are labels only (bar lengths not numeric); not extracted')
    return context, metrics, sections_without_values, warnings


def parse_category_insights_pdf(pdf_bytes, source_name='uploaded-pdf', context_overrides=None):
    """Parse a Seller Central Category Insights print PDF (bounded, pypdf text layer)."""
    if not isinstance(pdf_bytes, (bytes, bytearray)) or len(pdf_bytes) > MAX_PDF_BYTES:
        _fail('pdf_size_limit')
    try:
        from pypdf import PdfReader
    except ImportError:
        _fail('pdf_parser_unavailable')
    try:
        reader = PdfReader(io.BytesIO(bytes(pdf_bytes)))
        if len(reader.pages) > MAX_PDF_PAGES:
            _fail('pdf_page_limit')
        text = '\n'.join((page.extract_text() or '') for page in reader.pages)
    except Exception:
        _fail('pdf_unreadable')
    if len(text) > MAX_CSV_CHARS * 5:
        _fail('pdf_text_limit')
    context, metrics, sections_without_values, warnings = extract_pdf_metrics(text)
    if context_overrides:
        for key in ('category', 'marketplace', 'product_type', 'item_type'):
            if context_overrides.get(key):
                context[key] = context_overrides[key]
        context['context_source'] = 'caller_supplied_overrides'
    if not metrics:
        warnings.append('no metrics extracted from PDF text')
    return [_dataset('pdf', source_name, context, metrics, sections_without_values, warnings)]


def parse_category_insights_xlsx(xlsx_base64, source_name='uploaded-xlsx', sheet_name=''):
    """Parse an XLSX import via the bounded, formula-free XLSX→CSV path."""
    from .imports import xlsx_costs_to_csv
    csv_text = xlsx_costs_to_csv(xlsx_base64, sheet_name)
    datasets = parse_category_insights_csv(csv_text, source_name)
    for dataset in datasets:
        dataset['source']['source_type'] = 'xlsx'
    return datasets


def serialize_import(dataset):
    """Serialize one dataset to JSON with provenance intact (round-trip input)."""
    return json.dumps(dataset, sort_keys=True, ensure_ascii=False)


def deserialize_import(serialized):
    """Restore a serialized dataset, validating its shape; provenance must survive."""
    try:
        dataset = json.loads(serialized)
    except (ValueError, TypeError):
        _fail('import_serialization_invalid')
    if not isinstance(dataset, dict) or not isinstance(dataset.get('source'), dict) \
            or dataset['source'].get('parser_version') != PARSER_VERSION \
            or not isinstance(dataset.get('metrics'), list) \
            or not isinstance(dataset.get('context'), dict) \
            or dataset.get('never_live') is not True:
        _fail('import_serialization_invalid')
    for metric in dataset['metrics']:
        if not isinstance(metric, dict) or not {'section', 'label', 'value_display',
                                                'value_numeric', 'unit', 'confidence'} <= set(metric):
            _fail('import_serialization_invalid')
    return dataset


def compare_datasets(datasets):
    """Align datasets by (section, label); a missing value is an explicit null, never a zero."""
    keys = []
    seen = set()
    for dataset in datasets:
        for metric in dataset['metrics']:
            key = (metric['section'], metric['label'])
            if key not in seen:
                seen.add(key)
                keys.append(key)
    rows = []
    for section, label in keys:
        values = []
        for index, dataset in enumerate(datasets):
            found = next((m for m in dataset['metrics']
                          if m['section'] == section and m['label'] == label), None)
            values.append(None if found is None else {
                'dataset': index,
                'source_name': dataset['source']['source_name'],
                'value_display': found['value_display'],
                'value_numeric': found['value_numeric'],
                'unit': found['unit'],
                'confidence': found['confidence']})
        rows.append({'section': section, 'label': label, 'values': values})
    return {'datasets': len(datasets), 'compared_metrics': len(rows), 'rows': rows,
            'never_live': True}
