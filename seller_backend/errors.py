class Retryable(RuntimeError):
    """Known not to have been accepted, or a failed read; safe to reschedule."""
    def __init__(self,code,delay=2):
        super().__init__(code)
        self.code=code;self.delay=max(1,min(float(delay),3600))


class Rejected(RuntimeError):
    """Known rejected operation. Do not retry automatically."""


class UncertainWrite(RuntimeError):
    """A mutation may have reached the remote system. Reconcile before retry."""


class Blocked(RuntimeError):
    """A policy, identity or state precondition is no longer satisfied."""
