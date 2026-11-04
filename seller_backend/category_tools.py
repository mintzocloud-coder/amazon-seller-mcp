"""Category research tools (BotsTeam 2.0, Phase 2).

Five read-only tools. Every output carries source, freshness, sample
labelling and explicit UNAVAILABLE entries for metrics with no official
API surface. Nothing here estimates category sales, search volumes, or
return ratios, and nothing writes to Amazon.
"""

CATEGORY_TOOL_NAMES = ('research_amazon_category', 'analyze_category_demand',
                       'analyze_category_competition', 'analyze_category_returns',
                       'research_amazon_keywords', 'import_category_insights')


def register_category_tools(mcp, gateway, subject, safe_tool):
    """Register exactly the five category tools on the given MCP instance."""
    if mcp is None or gateway is None or subject is None or safe_tool is None:
        raise ValueError('Category tool registration requires mcp, gateway, subject and safe_tool')
    from .category_ops import CategoryOperations
    ops = CategoryOperations(gateway)

    @safe_tool()
    async def research_amazon_category(region: str, marketplace_id: str, category: str,
                                       product_type: str | None = None,
                                       item_type_keyword: str | None = None,
                                       date_range: str | None = None,
                                       fulfillment_model: str | None = None,
                                       sample_size: int | None = None) -> dict:
        """Sample-based category snapshot from official APIs only: demand proxy (sales ranks), competition and pricing distributions, sample rows, and explicit UNAVAILABLE entries for category trends, counts and ad spend. Sample only, never a category census; product_type is context, not a search filter."""
        return await ops.research_category(subject(), region, marketplace_id, category,
                                           product_type=product_type,
                                           item_type_keyword=item_type_keyword,
                                           date_range=date_range,
                                           fulfillment_model=fulfillment_model,
                                           sample_size=sample_size)

    @safe_tool()
    async def analyze_category_demand(region: str, marketplace_id: str, category: str,
                                      item_type_keyword: str | None = None,
                                      date_range: str | None = None,
                                      sample_size: int | None = None) -> dict:
        """Demand analysis from verified data only: sales-rank proxy plus browse-node buyer-preference topics when feedback is available. Search volume, popular keywords, seasonality and category growth return UNAVAILABLE unless Brand Analytics reports are verified for this account; they are never estimated."""
        return await ops.analyze_demand(subject(), region, marketplace_id, category,
                                        item_type_keyword=item_type_keyword,
                                        date_range=date_range, sample_size=sample_size)

    @safe_tool()
    async def analyze_category_competition(region: str, marketplace_id: str, category: str,
                                           item_type_keyword: str | None = None,
                                           sample_size: int | None = None) -> dict:
        """Sample-based competition analysis: per-ASIN offer counts, seller counts, prices, sales ranks, brand concentration and review signals. Category-wide seller/brand/ASIN counts return UNAVAILABLE; the sample is labelled, never presented as a census."""
        return await ops.analyze_competition(subject(), region, marketplace_id, category,
                                             item_type_keyword=item_type_keyword,
                                             sample_size=sample_size)

    @safe_tool()
    async def analyze_category_returns(region: str, marketplace_id: str, category: str,
                                       item_type_keyword: str | None = None,
                                       sample_size: int | None = None) -> dict:
        """Return analysis split into category-wide browse-node return topics/trends and product-specific observations (UNAVAILABLE in Phase 2: no official per-ASIN return rate exists). Topics are reasons mentioned, never a return ratio; no ratio is computed."""
        return await ops.analyze_returns(subject(), region, marketplace_id, category,
                                         item_type_keyword=item_type_keyword,
                                         sample_size=sample_size)

    @safe_tool()
    async def research_amazon_keywords(region: str, marketplace_id: str,
                                       keywords: list[str]) -> dict:
        """Keyword evidence from official APIs only: first-page catalog match counts (NOT search volume), top matched ASINs and per-keyword competition proxies. Exact search volumes return UNAVAILABLE unless Brand Analytics reports are verified for this account; volumes are never invented."""
        return await ops.research_keywords(subject(), region, marketplace_id, keywords)

    @safe_tool()
    async def import_category_insights(sources: list[dict]) -> dict:
        """Import user-supplied Category Insights data (PDF, CSV or XLSX) into provenance-labelled datasets with multi-source comparison. Each source: {source_type: 'pdf'|'csv'|'xlsx', content: base64 for pdf/xlsx or raw text for csv, source_name, sheet_name (xlsx only), context_overrides (pdf only: category/marketplace/product_type/item_type)}. Imported numbers are NEVER live Amazon data: every value carries a confidence label (exact, display_rounded, extraction_split, threshold, ambiguous_series, labels_only, no_data, unparseable), rounded display magnitudes are never exact counts, and datasets are returned — not stored — for caller-side use and Phase 5 scoring inputs."""
        from .category_import import (MAX_SOURCES, compare_datasets,
                                      parse_category_insights_csv,
                                      parse_category_insights_pdf,
                                      parse_category_insights_xlsx)
        if not isinstance(sources, list) or not 1 <= len(sources) <= MAX_SOURCES:
            raise ValueError('import_category_insights requires 1-5 sources')
        datasets = []
        warnings = []
        for position, source in enumerate(sources):
            if not isinstance(source, dict):
                raise ValueError('import source must be an object')
            source_type = source.get('source_type')
            content = source.get('content')
            source_name = source.get('source_name') or 'source-%d' % (position + 1)
            if source_type == 'csv':
                if not isinstance(content, str):
                    raise ValueError('csv source content must be text')
                parsed = parse_category_insights_csv(content, source_name)
            elif source_type == 'pdf':
                if not isinstance(content, str):
                    raise ValueError('pdf source content must be base64 text')
                try:
                    import base64 as _base64
                    pdf_bytes = _base64.b64decode(content, validate=True)
                except Exception:
                    raise ValueError('pdf source content is not valid base64')
                parsed = parse_category_insights_pdf(
                    pdf_bytes, source_name, source.get('context_overrides'))
            elif source_type == 'xlsx':
                if not isinstance(content, str):
                    raise ValueError('xlsx source content must be base64 text')
                parsed = parse_category_insights_xlsx(
                    content, source_name, source.get('sheet_name') or '')
            else:
                raise ValueError('unknown import source_type')
            datasets.extend(parsed)
            for dataset in parsed:
                warnings.extend(dataset['warnings'])
        return {'datasets': datasets, 'comparison': compare_datasets(datasets),
                'warnings': warnings, 'never_live': True,
                'note': 'Imported numbers are user-supplied file contents, not live Amazon data; '
                        'rounded display magnitudes are never exact counts.'}
