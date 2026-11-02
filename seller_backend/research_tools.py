"""Public read-only Amazon research MCP tools.

Registered through safe_tool() exactly like every other tool module, so
provider errors map to safe tool errors and unauthenticated calls are denied.
Tool arguments are explicit and typed; there is deliberately no snapshot,
URL, credential, or free-form payload parameter anywhere in this module.
All evidence is collected fresh inside the request by ResearchOperations.
"""
from .research_ops import ResearchOperations

RESEARCH_TOOL_NAMES = (
    'research_product_opportunity',
    'analyze_competitor',
    'compare_competitor_asins',
    'calculate_product_profitability',
    'score_product_launch_opportunity',
)


def register_research_tools(mcp, gateway, subject, safe_tool):
    """Register exactly the five research tools on the given MCP instance.

    The tools are registered through safe_tool(), which closes over the given
    mcp instance in the application construction path; mcp is accepted here so
    the registration target is explicit and the call matches the application
    wiring in seller_backend.app.build_app.
    """
    if mcp is None or gateway is None or subject is None or safe_tool is None:
        raise ValueError('Research tool registration requires mcp, gateway, subject and safe_tool')
    ops = ResearchOperations(gateway)

    @safe_tool()
    async def research_product_opportunity(region: str, marketplace_id: str,
                                           keywords: list[str] | None = None,
                                           seed_asins: list[str] | None = None,
                                           price: str | None = None,
                                           currency: str | None = None,
                                           cost: str | None = None,
                                           profile_id: str | None = None,
                                           amazon_fulfilled: bool = True) -> dict:
        """Rank product candidates from keywords or seed ASINs, up to 20, with catalog facts, offer observations, fee/profit evidence when price/cost are supplied, optional Ads evidence, score breakdowns and warnings. Amazon-only data; one page only; no sales estimate."""
        return await ops.product_opportunity(subject(), region, marketplace_id, keywords=keywords,
                                             seed_asins=seed_asins, price=price, currency=currency,
                                             cost=cost, profile_id=profile_id,
                                             amazon_fulfilled=amazon_fulfilled)

    @safe_tool()
    async def analyze_competitor(region: str, marketplace_id: str, asin: str,
                                 price: str | None = None, currency: str | None = None,
                                 profile_id: str | None = None,
                                 amazon_fulfilled: bool = True) -> dict:
        """Analyze one competitor ASIN: catalog summary, image counts (not image content), dimensions, relationships, classifications, sales ranks, offer landscape, competitive price facts, fee estimate on an explicit price, optional Ads evidence and evidence completeness. No sales estimate is produced."""
        return await ops.analyze_competitor(subject(), region, marketplace_id, asin, price=price,
                                            currency=currency, profile_id=profile_id,
                                            amazon_fulfilled=amazon_fulfilled)

    @safe_tool()
    async def compare_competitor_asins(region: str, marketplace_id: str, asins: list[str],
                                       profile_id: str | None = None) -> dict:
        """Compare 2 to 10 unique ASINs in one marketplace: normalized rows, comparable fields, missing-data matrix, factor scores and deterministic ranking. No cross-market joins."""
        return await ops.compare_competitor_asins(subject(), region, marketplace_id, asins,
                                                  profile_id=profile_id)

    @safe_tool()
    async def calculate_product_profitability(region: str, marketplace_id: str, asin: str,
                                              currency: str, price: str, landed_cost: str,
                                              inbound_cost: str,
                                              other_costs: list[str] | None = None,
                                              amazon_fulfilled: bool = True) -> dict:
        """Estimate Amazon fees and profitability for one ASIN from an explicit price and costs using Decimal arithmetic. Break-even price is labeled approximate."""
        return await ops.calculate_profitability(subject(), region, marketplace_id, asin, currency,
                                                 price, landed_cost, inbound_cost,
                                                 other_costs=other_costs,
                                                 amazon_fulfilled=amazon_fulfilled)

    @safe_tool()
    async def score_product_launch_opportunity(region: str, marketplace_id: str, asin: str,
                                               price: str | None = None,
                                               currency: str | None = None,
                                               cost: str | None = None,
                                               profile_id: str | None = None,
                                               amazon_fulfilled: bool = True) -> dict:
        """Score a launch opportunity 0-100 only when minimum evidence is met (at least three non-Ads factors, at least 50% weight coverage), with factor values, renormalized weights, evidence coverage and a low/medium/high confidence label. Scores are comparable only within the same marketplace and category context."""
        return await ops.score_launch_opportunity(subject(), region, marketplace_id, asin,
                                                  price=price, currency=currency, cost=cost,
                                                  profile_id=profile_id,
                                                  amazon_fulfilled=amazon_fulfilled)
