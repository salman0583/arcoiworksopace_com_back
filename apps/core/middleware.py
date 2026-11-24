import re
from django.conf import settings
from django.http import JsonResponse


class DemoModeRestrictionMiddleware:
    """
    Middleware that enforces demo-mode restrictions when DEMO_MODE and DEMO_RESTRICTIONS_ENABLED are set to True.
    Prevents unauthorized destruction of core demo data (e.g. deleting users, purging audit logs, wiping master taxonomy).
    """

    # Endpoints strictly blocked from destructive actions (DELETE / high-risk mutations) in demo mode
    BLOCKED_PATTERNS = [
        (re.compile(r'^/api/v1/employees/\d+/?$'), ['DELETE']),
        (re.compile(r'^/api/v1/audit-logs/.*$'), ['DELETE', 'POST', 'PUT', 'PATCH']),
        (re.compile(r'^/api/v1/auth/reset-password/?$'), ['POST']),
    ]

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(settings, 'DEMO_MODE', False) and getattr(settings, 'DEMO_RESTRICTIONS_ENABLED', False):
            path = request.path
            method = request.method.upper()

            for pattern, methods in self.BLOCKED_PATTERNS:
                if pattern.match(path) and method in methods:
                    return JsonResponse(
                        {
                            'detail': (
                                'This administrative action is disabled in demo mode. '
                                'The system is running with demo evaluation safeguards enabled.'
                            ),
                            'demo_restriction': True,
                        },
                        status=403
                    )

        return self.get_response(request)
