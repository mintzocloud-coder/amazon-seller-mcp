"""Operator approval registration; never creates identities or stores credentials."""
from pydantic import StrictBool
from .onboarding import CompanyOnboarding


def register_onboarding_tools(safe_tool,subject,store):
    """Register with the existing authenticated/safe tool boundary only.

    Registration has no database/provider side effects. The authenticated subject
    resolver supplies the actor; tool arguments cannot select an identity or role.
    """
    onboarding=CompanyOnboarding(store)

    @safe_tool()
    def admin_approve_seller(company: str,region: str,seller_id: str,
                             ownership_verified: StrictBool) -> dict:
        """Trusted global operator only: approve one company/region/seller binding after independent ownership verification.

        Set ownership_verified=true only after independently verifying the exact
        company's ownership of this regional seller account. This attestation does
        not grant identity/admin rights or connect Amazon credentials. Fresh seller
        OAuth authorization is still required and is independently checked before
        token storage. Existing regional bindings cannot be replaced or shared.
        """
        who=subject()
        if ownership_verified is not True:
            raise ValueError('Independent seller ownership verification is required')
        onboarding.approve_seller(who,company,region,seller_id)
        return {'status':'seller_approved','company':company,'region':region,
                'seller_id':seller_id,'oauth_connection_required':True}
