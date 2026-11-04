"""Tests for Category Phase 3 import (PDF/CSV/XLSX parse, provenance, comparison)."""
import base64
import io
import json
import unittest

from seller_backend.category_import import (
    compare_datasets, deserialize_import, extract_pdf_metrics,
    parse_category_insights_csv, parse_category_insights_pdf,
    parse_category_insights_xlsx, parse_value_display, serialize_import)

PDF_TEXT = '\n'.join([
    'Display Insight for the Category Home & Kitchen in United States',
    'Area Rugs: Performance',
    'Most Popular Keywords',
    '16,423,002 9x12 area rug',
    '92,190,413 rug',
    'Glance Views',
    'Search to purchase ratio',
    '3 .2‰',
    '4.4‰ product type average',
    'Return Ratio',
    '11.0%',
    '9.5% product type average',
    'Reasons for returns',
    '27% No longer needed/wanted',
    '6% Too small',
    'Number of sellers',
    '>1000',
    'Number of new brands',
    '21.5K',
    'Number of ASINs',
    '3 7.3 M',
    'Number of new ASINs',
    '3 2.4M',
    'Offers per ASIN',
    '1',
    'Star Ratings',
    '4+',
    '3',
    'Advertisement Spend',
    'Average daily Ad spend is $0.2',
    'Majority spend upto $0.4',
    'Conversion Rate per Price Range',
    'No data Present',
    'Units Sold',
    '03/11/2026, 22:35 Selection Guidance',
])


def metric(dataset, section, label):
    return next(m for m in dataset['metrics']
                if m['section'] == section and m['label'] == label)


class ValueDisplayTests(unittest.TestCase):
    def test_value_shapes(self):
        cases = [
            ('11.0%', '11.0', '%', 'exact'),
            ('3.2‰', '3.2', '‰', 'exact'),
            ('$0.2', '0.2', '$', 'exact'),
            ('21.5K', '21500', None, 'display_rounded'),
            ('37.3M', '37300000', None, 'display_rounded'),
            ('>1000', '1000', None, 'threshold'),
            ('3 7.3 M', '37300000', None, 'display_rounded_extraction_split'),
            ('92,190,413', '92190413', None, 'exact'),
            ('No data Present', None, None, 'no_data'),
            ('lots', None, None, 'unparseable'),
        ]
        for raw, numeric, unit, confidence in cases:
            with self.subTest(raw=raw):
                parsed = parse_value_display(raw)
                self.assertEqual(parsed['value_numeric'], numeric)
                self.assertEqual(parsed['unit'], unit)
                self.assertEqual(parsed['confidence'], confidence)


class CsvImportTests(unittest.TestCase):
    HEADER = 'category,marketplace,metric_section,metric_label,value_display,note\n'

    def test_grouped_datasets_and_normalised_headers(self):
        text = (self.HEADER
                + 'Home & Kitchen,United States,demand,Search to purchase ratio,3.2‰,\n'
                + 'Home & Kitchen,United States,returns,Return Ratio,11.0%,\n'
                + 'Home & Kitchen,Germany,returns,Return Ratio,9.0%,\n')
        datasets = parse_category_insights_csv(text, 'test.csv')
        self.assertEqual(len(datasets), 2)
        self.assertEqual(datasets[0]['context']['marketplace'], 'United States')
        self.assertEqual(len(datasets[0]['metrics']), 2)
        self.assertEqual(metric(datasets[0], 'returns', 'Return Ratio')['value_numeric'], '11.0')
        self.assertTrue(all(d['never_live'] for d in datasets))
        underscored = text.replace('metric_section', 'metric-section').replace('metric_label', 'metric-label')
        self.assertEqual(len(parse_category_insights_csv(underscored, 'test.csv')), 2)

    def test_csv_failures_and_flagged_rows(self):
        with self.assertRaises(ValueError):
            parse_category_insights_csv('category,marketplace,metric_label\nHome,US,X\n', 't.csv')
        with self.assertRaises(ValueError):
            parse_category_insights_csv(self.HEADER + 'Home,US,returns,Return Ratio\n', 't.csv')
        flagged = parse_category_insights_csv(
            self.HEADER + 'Home & Kitchen,United States,returns,Return Ratio,lots,\n'
            + 'Home & Kitchen,United States,returns,Return Ratio,11.0%,\n'
            + ',United States,returns,Return Ratio,11.0%,\n', 't.csv')
        self.assertEqual(len(flagged[0]['metrics']), 1)
        self.assertEqual(metric(flagged[0], 'returns', 'Return Ratio')['confidence'], 'unparseable')
        self.assertTrue(any('duplicate metric' in w for w in flagged[0]['warnings']))
        self.assertTrue(any('missing category' in w for w in flagged[0]['warnings']))


class PdfExtractTests(unittest.TestCase):
    def test_acceptance_layout_extraction(self):
        context, metrics, sections_without_values, warnings = extract_pdf_metrics(PDF_TEXT)
        self.assertEqual(context['category'], 'Home & Kitchen')
        self.assertEqual(context['marketplace'], 'United States')
        self.assertEqual(context['item_type'], 'Area Rugs')
        self.assertEqual(context['print_date_raw'], '03/11/2026, 22:35')
        self.assertIsNone(context['window'])
        dataset = {'metrics': metrics}
        kw = metric(dataset, 'keywords', 'rug')
        self.assertEqual(kw['value_numeric'], '92190413')
        self.assertEqual(kw['confidence'], 'ambiguous_series')
        ratio = metric(dataset, 'demand', 'Search to purchase ratio')
        self.assertEqual(ratio['value_display'], '3.2‰')
        self.assertEqual(ratio['confidence'], 'display_rounded_extraction_split')
        self.assertEqual(metric(dataset, 'returns', 'Return Ratio')['value_numeric'], '11.0')
        self.assertEqual(metric(dataset, 'return_reasons', 'No longer needed/wanted')['value_display'], '27%')
        self.assertEqual(metric(dataset, 'offer_selection', 'Number of sellers')['confidence'], 'threshold')
        asins = metric(dataset, 'offer_selection', 'Number of ASINs')
        self.assertEqual(asins['value_display'], '37.3M')
        self.assertEqual(asins['confidence'], 'display_rounded_extraction_split')
        self.assertEqual(metric(dataset, 'offer_selection', 'Number of new ASINs')['value_display'], '32.4M')
        self.assertEqual(metric(dataset, 'offer_selection', 'Offers per ASIN')['value_numeric'], '1')
        self.assertEqual(metric(dataset, 'star_ratings', '4+')['confidence'], 'labels_only')
        self.assertEqual(metric(dataset, 'advertising', 'Average daily Ad spend')['value_numeric'], '0.2')
        self.assertEqual(metric(dataset, 'conversion', 'Conversion Rate per Price Range')['confidence'], 'no_data')
        self.assertIn('Units Sold: trend chart only, no extractable values', sections_without_values)
        self.assertTrue(any('window' in w for w in warnings))

    def test_icon_prefixed_headers_and_keyword_subtitle(self):
        text = '\n'.join([
            'Display Insight for the Category Home & Kitchen in United States',
            'Area Rugs: Performance Showing last',
            'Most Popular Keywords',
            'Most searched keywords across these ASINs in United States',
            '92,190,413 rug',
            'Return Ratio',
            '11.0%',
            'Number of new brands',
            '21.5K',
        ])
        context, metrics, _, _ = extract_pdf_metrics(text)
        self.assertEqual(context['item_type'], 'Area Rugs')
        dataset = {'metrics': metrics}
        self.assertEqual(metric(dataset, 'keywords', 'rug')['confidence'], 'ambiguous_series')
        self.assertEqual(metric(dataset, 'returns', 'Return Ratio')['value_numeric'], '11.0')
        self.assertEqual(metric(dataset, 'offer_selection', 'Number of new brands')['value_numeric'],
                         '21500')
        icon_text = text.replace('Return Ratio', '\ue63d Return Ratio')
        _, icon_metrics, _, _ = extract_pdf_metrics(icon_text)
        self.assertEqual(metric({'metrics': icon_metrics}, 'returns', 'Return Ratio')['value_numeric'],
                         '11.0')

    def test_pdf_guards(self):
        with self.assertRaises(ValueError):
            parse_category_insights_pdf(b'not a pdf at all', 'bad.pdf')
        with self.assertRaises(ValueError):
            parse_category_insights_pdf(b'x' * 5_000_001, 'big.pdf')


class XlsxImportTests(unittest.TestCase):
    def test_xlsx_round_trip_and_formula_rejection(self):
        from openpyxl import Workbook
        book = Workbook()
        sheet = book.active
        sheet.append(['category', 'marketplace', 'metric_label', 'value_display'])
        sheet.append(['Home & Kitchen', 'United States', 'Return Ratio', '11.0%'])
        buffer = io.BytesIO()
        book.save(buffer)
        datasets = parse_category_insights_xlsx(
            base64.b64encode(buffer.getvalue()).decode(), 'test.xlsx')
        self.assertEqual(len(datasets), 1)
        self.assertEqual(datasets[0]['source']['source_type'], 'xlsx')
        self.assertEqual(metric(datasets[0], 'imported', 'Return Ratio')['value_numeric'], '11.0')
        book2 = Workbook()
        sheet2 = book2.active
        sheet2.append(['category', 'marketplace', 'metric_label', 'value_display'])
        sheet2.append(['Home & Kitchen', 'United States', 'Return Ratio', '=1+1'])
        buffer2 = io.BytesIO()
        book2.save(buffer2)
        with self.assertRaises(ValueError):
            parse_category_insights_xlsx(
                base64.b64encode(buffer2.getvalue()).decode(), 'formula.xlsx')


class ProvenanceAndComparisonTests(unittest.TestCase):
    def test_serialization_round_trip(self):
        datasets = parse_category_insights_csv(
            'category,marketplace,metric_label,value_display\n'
            'Home & Kitchen,United States,Return Ratio,11.0%\n', 'a.csv')
        restored = deserialize_import(serialize_import(datasets[0]))
        self.assertEqual(restored, datasets[0])
        tampered = json.loads(serialize_import(datasets[0]))
        tampered['source']['parser_version'] = 'other-1'
        with self.assertRaises(ValueError):
            deserialize_import(json.dumps(tampered))
        tampered = json.loads(serialize_import(datasets[0]))
        tampered['never_live'] = False
        with self.assertRaises(ValueError):
            deserialize_import(json.dumps(tampered))

    def test_comparison_aligns_and_nulls_missing(self):
        left = parse_category_insights_csv(
            'category,marketplace,metric_label,value_display\n'
            'Home & Kitchen,United States,Return Ratio,11.0%\n'
            'Home & Kitchen,United States,Offers per ASIN,1\n', 'a.csv')[0]
        right = parse_category_insights_csv(
            'category,marketplace,metric_label,value_display\n'
            'Home & Kitchen,Germany,Return Ratio,9.0%\n', 'b.csv')[0]
        comparison = compare_datasets([left, right])
        self.assertEqual(comparison['datasets'], 2)
        ratio_row = next(r for r in comparison['rows'] if r['label'] == 'Return Ratio')
        self.assertEqual([v['value_numeric'] for v in ratio_row['values']], ['11.0', '9.0'])
        offers_row = next(r for r in comparison['rows'] if r['label'] == 'Offers per ASIN')
        self.assertIsNone(offers_row['values'][1])
        self.assertTrue(comparison['never_live'])


if __name__ == '__main__':
    unittest.main()
