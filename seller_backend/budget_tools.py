"""Authenticated company-bound budget policy configuration tools."""
from decimal import Decimal
from typing import Annotated

from pydantic import Field

from .budget_rules import BudgetRule, BudgetRules


def register_budget_tools(safe_tool, subject, store, gateway):
    @safe_tool()
    def save_advertising_budget_rule(rule: Annotated[dict, Field(description="Required keys: region (NA, EU or FE), profile_id (numeric string), currency (USD, GBP, INR, CAD, MXN or EUR), campaign_ids (list of 1-25 unique numeric ids; a scoped rule lists exactly one paused campaign), target_acos (number greater than 0 and at most 1), min_clicks (integer, at least 20), min_spend (number greater than 0), min_daily_budget and max_daily_budget (numbers with at most two decimals, min at most max), max_combined_daily_budget (number greater than 0, at least min_daily_budget times the number of campaigns), max_daily_spend (number greater than 0). Optional keys with defaults: max_step (default 0.05, greater than 0 and at most 0.10), cooldown_seconds (default 86400, 86400-2592000), reporting_window_days (default 14, 14-31), reporting_lag_days (default 15, 15-60, and window plus lag at most 95), interval_seconds (default 3600, 3600-86400), enabled (default true). No other keys are accepted. The worker only ever applies a rule to provider-proven paused campaigns.")]) -> dict:
        """Save a standing campaign daily-budget rule. Combined ceiling covers only selected campaigns; observed spend is not a real-time spend guarantee. Required: region (NA|EU|FE), profile_id (numeric string), currency, campaign_ids (1-25 unique numeric ids; a scoped rule lists exactly one paused campaign), target_acos (0 < acos <= 1), min_clicks (int >= 20), min_spend (> 0), min_daily_budget and max_daily_budget (cents, min <= max), max_combined_daily_budget (>= min x campaign count), max_daily_spend (> 0). Optional: max_step (default 0.05), cooldown_seconds (default 86400), reporting_window_days (default 14), reporting_lag_days (default 15, window + lag <= 95), interval_seconds (default 3600), enabled (default true). No other keys. The worker applies rules only to provider-proven paused campaigns."""
        who = subject()
        parsed = BudgetRule.model_validate(rule)
        gateway.ads._authorized(who, parsed.region, parsed.profile_id)
        if parsed.max_daily_budget > Decimal(str(gateway.ads.limits.max_daily_budget)):
            raise ValueError('Rule exceeds configured backend daily budget ceiling')
        return BudgetRules(store).save(who, parsed)

    @safe_tool()
    def list_advertising_budget_rules() -> dict:
        """List this company's campaign budget rules, cooldown and pending reconciliation state."""
        return {'rules': BudgetRules(store).list(subject())}
