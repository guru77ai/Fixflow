"""
Shared DRF API views for the core application.
"""
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


class SchemaView(SpectacularAPIView):
    """API schema without tenant context requirements."""
    tenant_context_required = False


class SwaggerView(SpectacularSwaggerView):
    """Swagger UI without tenant context requirements."""
    tenant_context_required = False
