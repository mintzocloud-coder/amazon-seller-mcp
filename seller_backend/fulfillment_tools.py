"""Authenticated registration of reviewed, read-only fulfillment tools."""
from .fulfillment_ops import FulfillmentOperations


def register_fulfillment_tools(safe_tool, subject, gateway):
    operations = FulfillmentOperations(gateway)

    @safe_tool()
    async def list_inbound_plans(payload: dict) -> dict:
        """List one inbound plan page. Requires region and marketplace_id; optional page_size, pagination_token, status, sort_by, sort_order."""
        return await operations.list_inbound_plans(subject(), payload)

    @safe_tool()
    async def get_inbound_plan(payload: dict) -> dict:
        """Read a company inbound plan using region, marketplace_id, inbound_plan_id."""
        return await operations.get_inbound_plan(subject(), payload)

    @safe_tool()
    async def list_inbound_plan_shipments(payload: dict) -> dict:
        """Read the plan's selected shipment summaries using region, marketplace_id, inbound_plan_id."""
        return await operations.list_inbound_plan_shipments(subject(), payload)

    @safe_tool()
    async def list_inbound_plan_items(payload: dict) -> dict:
        """Read one item page with region, marketplace_id, inbound_plan_id; optional page_size and pagination_token."""
        return await operations.list_inbound_plan_items(subject(), payload)

    @safe_tool()
    async def get_inbound_shipment(payload: dict) -> dict:
        """Read a shipment using region, marketplace_id, inbound_plan_id, shipment_id after checking its parent plan."""
        return await operations.get_shipment(subject(), payload)

    @safe_tool()
    async def list_inbound_shipment_items(payload: dict) -> dict:
        """Read one shipment item page using region, marketplace_id, inbound_plan_id, shipment_id; optional page_size and pagination_token."""
        return await operations.list_shipment_items(subject(), payload)

    @safe_tool()
    async def get_inbound_operation_status(payload: dict) -> dict:
        """Read an asynchronous operation using region and operation_id, scoped to the company's seller account."""
        return await operations.get_inbound_operation_status(subject(), payload)

    @safe_tool()
    async def list_outbound_orders(payload: dict) -> dict:
        """Read a bounded outbound order-status page; buyer contact/address fields are excluded. Payload requires region ('NA', 'EU' or 'FE'); updated_after (ISO 8601), page_token and shipments are optional."""
        return await operations.list_outbound_orders(subject(), payload)

    @safe_tool()
    async def get_outbound_order(payload: dict) -> dict:
        """Read one outbound order's status and tracking with buyer contact/address fields excluded. Payload requires region ('NA', 'EU' or 'FE') and order_id; shipments is optional."""
        return await operations.get_outbound_order(subject(), payload)
