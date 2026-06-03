from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import TemplateView
from rest_framework.routers import DefaultRouter
from rest_framework.schemas import get_schema_view
from rest_framework_simplejwt.views import TokenRefreshView
from repository.views import CustomTokenObtainPairView, ResearchPaperViewSet

router = DefaultRouter()
router.register(r'papers', ResearchPaperViewSet, basename='paper')

schema_view = get_schema_view(
    title='Secure Academic Repository API',
    description='OpenAPI schema for the repository REST API.',
    version='1.0.0',
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include(router.urls)),
    path('', include('repository.urls')),
    path('api/token/', CustomTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/schema/', schema_view, name='openapi-schema'),
    path(
        'api/docs/redoc/',
        TemplateView.as_view(
            template_name='repository/redoc.html',
            extra_context={'schema_url': '/api/schema/'},
        ),
        name='api_docs_redoc',
    ),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)