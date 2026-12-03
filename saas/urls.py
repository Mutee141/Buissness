from django.contrib import admin
from django.contrib.auth import logout
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.shortcuts import redirect
from rest_framework.authtoken.views import obtain_auth_token
from drf_yasg.views import get_schema_view
from drf_yasg import openapi
from rest_framework import permissions

schema_view = get_schema_view(
    openapi.Info(
        title="NexaOps API",
        default_version='v1',
        description="AI-powered business operations platform API",
        contact=openapi.Contact(email="api@nexaops.com"),
    ),
    public=True,
    permission_classes=[permissions.AllowAny],
)

def custom_logout_redirect(request):
    logout(request)
    return redirect('/')


urlpatterns = [
    path('admin/',      admin.site.urls),
    path('accounts/',   include('allauth.urls')),
    path('logout/', custom_logout_redirect, name='custom_logout_redirect'),
    path('',   include('core.urls')),
    
   
    path('api/token/',  obtain_auth_token, name='api_token_auth'),
    path('api/docs/',   schema_view.with_ui('swagger', cache_timeout=0), name='api_docs'),

    
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)