"""
Shared DRF API views for the core application.
"""
import logging

from django.db import connection
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger('apps.security')


class SchemaView(SpectacularAPIView):
    """API schema without tenant context requirements."""
    tenant_context_required = False


class SwaggerView(SpectacularSwaggerView):
    """Swagger UI without tenant context requirements."""
    tenant_context_required = False


class HealthView(APIView):
    """
    Readiness probe for load balancers and orchestrators.

    Anonymous and unauthenticated by design: it only verifies database
    connectivity and returns a minimal status, never infrastructure
    details, versions, or paths.
    """
    permission_classes = [AllowAny]
    authentication_classes = []
    tenant_context_required = False

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1')
        except Exception:
            logger.exception('Health check failed: database unreachable')
            return Response({'status': 'unavailable'}, status=503)
        return Response({'status': 'ok'})
