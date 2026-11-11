class Retryable(RuntimeError):
    """Known not to have been accepted, or a failed read; safe to reschedule."""
    def __init__(self,code,delay=2):
        super().__init__(code)
        self.code=code;self.delay=max(1,min(float(delay),3600))


class Rejected(RuntimeError):
    """Known rejected operation. Do not retry automatically."""


class ProviderRejected(Rejected):
    """HTTP rejection metadata only; never retain bodies or header collections."""
    def __init__(self, status, request_id=None):
        import re
        if type(status) is not int or not 400 <= status < 500:
            raise ValueError('Invalid rejection status')
        super().__init__('amazon_http_' + str(status))
        self.diagnostics = {
            'http_status': status,
            # Classification is inferred from HTTP status, not an Amazon body code.
            'provider_error_classification': {401:'authentication_failed',403:'access_denied'}.get(status,'request_rejected'),
        }
        if isinstance(request_id,str) and re.fullmatch(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}',request_id):
            self.diagnostics['amazon_request_id'] = request_id.lower()


class UnsupportedReportType(ValueError):
    """Local report type/region guard; no upstream request has been made."""


class UncertainWrite(RuntimeError):
    """A mutation may have reached the remote system. Reconcile before retry."""


class Blocked(RuntimeError):
    """A policy, identity or state precondition is no longer satisfied."""
